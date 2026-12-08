## SELL V1.1 position compatibility and recovery decision (2026-11-24)

Baseline `39e64455af9b013f05e1e820e0dc2775022d9bdd`. The omitted primary
exchange in the first SELL acquisition is supported by a SELL-only SDK pair
check. The original single-use slot has no verified independent retirement
and successor consumption anchor. Eligibility assessment and runtime therefore
deny recovery across missing, restored or invalid state. The Owner selected
the NO-GO disposition. No production state was accessed during development.

The [recovery contract, forensic baseline and independent audit](IBKR_PAPER_SELL_V11.md)
record the protected digest and verification scope. Developer SELL tests: 109
passed including two synthetic PTY cases. Independent SELL review: 107 passed
with those two cases deselected. Deployment and real actions remain blocked.

## Paper local recovery decision and implementation (2026-11-23)

Baseline: latest GitHub main `8b5fab7dc6d23a321c26e94610e6d307c8582943`,
merged PR83. Independent checkout: /private/tmp/alphaforge-paper-safe-recovery,
branch feature/paper-local-presend-recovery. Original workspace edits, historical
deployments and state remain unchanged. No real Slot/private evidence/credential
read, Broker connection, TWS change, closure, order, spending or merge occurred.

Decision: GO for the bounded offline implementation, not actual execution.
The supplied previous chat-only review was treated as an unverified lead. Both
developer and independent Astra High decision reviewer inspected original code
and independently reproduced its 147-file source/deployment checksums. The
original durable-before-send ordering supports local non-send under explicitly
trusted execution and evidence custody; it does not prove account-global history.
See IBKR_PAPER_LOCAL_RECOVERY_DECISION.md for premises, risks and blocked cases.

The new default-off policy reuses the canonical Slot, exact failure replay,
locks, TTY approval, atomic retirement and existing functional successor. It
requires the supported historical deployment, a checksum retained from a prior
inspection and explicit personally known provenance/custody premises. Strict
history policy remains default. Replay/runtime prohibit cross-profile authority;
old history is retained and a consumed successor cannot recursively recover.

First local matrix: 68 passed, 8 fork warnings, 23.68s under macOS network and
actual private-state/key-path read denial plus Python socket denial. Subsequent
boundary injection found inherited stale cleanup after a commit-success/return-
exception in the successor adapter. It did not permit sending but made replay
inconsistent. The adapter now fences all further writes after append uncertainty.
The developer regression after that repair passed: 397 passed, 49 warnings,
292.31s. Independent Astra High identified and tested the memory-bookkeeping
interruption window as part of that repair. Its pre-clock affected matrix passed
292 tests, 35 warnings, 121.06s. These runs used source inventory
976ac1234c200ac1dd7f1abe0ec76cca1226f6900bb02b992f9d8350f50ac725.

Final review added teardown <= current UTC and closure >= teardown checks.
Independent verification of this final version passed all 121 local/attack tests
(80 developer plus 41 independent), 11 warnings, 29.68s, without failures/skips.
Independent implementation audit PASS, no unresolved blocking finding. The larger
matrices were not rerun after this clock-only change and are not attributed to
the final digest. The final local suite includes actual-launcher TTY closure and
functional successor. Counts overlap and must not be added together.
See IBKR_PAPER_LOCAL_RECOVERY_AUDIT.md for the complete scope and fingerprints.
Final protected inventory (161 files):
a1cee8fde7df8953f2c49648033ff26444f273e3bb1e536532872b13cafb8b7b.

Locked dependencies were copied into the independent venv from the prior reviewed
environment. Initial temporary-cache sync attempts lacked offline build packages;
after verification finished, standard `uv sync --locked --offline` using the
existing default cache succeeded and installed this candidate's editable package.
No download or lock modification occurred. All 40 applicable locked dependencies
matched, Python 3.12.16 and protobuf 7.36.2. Verification explicitly loaded this
candidate's source through the isolated SDK verifier. No full local suite or
remote CI result is claimed here. Default describe remains DISABLED; real Slot
eligibility, personally known custody/provenance and fresh action approvals remain
outside this offline acceptance. No actual prior-checksum value was read or used.
Post-sync ordinary Python core/financial/default-CLI verification: 63 passed,
1 warning, 0.73s under the same OS denial. Final 13 audit fingerprints and protected
inventory independently match; Ruff lint/format and diff checks passed. These
checks add no real execution authority.

Delivered https://github.com/liltonyli/AlphaForge/pull/84 from the independent
branch. Implementation commit: 7d12dda7a07137cdd11867c66bf2bb0f33213fec.
Only this delivery record changes afterward; protected source/test fingerprints
remain the independently reviewed versions. PR is open and unmerged, with no
deployment or action authorization. Exact-final-HEAD CI is pending at this record;
the PR body records subsequent CI status without borrowing earlier results.

## CI regression: ordinary pytest runtime gate (2026-11-21)

Follow-up independent Astra High verification accepted the bounded test fix:
ordinary process **1 passed in 0.56 seconds**, isolated process **1 passed in
0.57 seconds**, both with OS/Python network denial and no SDK staging. Exact
isolation/source rejections and private-state/TTY sentinels remain; no skip or
production change. The audit records the final test fingerprint. New-HEAD CI
delivery is tracked in PR #80; the failed run below remains part of the history.

The coordinating agent reported PR #80 push CI
[run 44901795275](https://github.com/liltonyli/AlphaForge/actions/runs/44901795275)
for commit `531e509` failed one test, with 7,332 passed and 872 skipped.
`test_default_launcher_is_inert_and_has_no_authorization_flags` expected the
source-selection rejection while ordinary CI pytest correctly stopped first at
the earlier non-isolated-Python rejection. Earlier local verification had used
the pinned `-I` harness, so it had not exercised the ordinary-process expectation.

Only that test's expected rejection now accounts for the actual runtime: ordinary
Python must fail `buy_isolated_python`; supported isolated Python must continue
to reject missing/wrong source pins with `buy_source_not_approved`. Both assertions
still run, and neither is skipped. The canonical-root and TTY failure sentinels
remain in place. No production code, isolation/source check ordering, authority
gate, source pin or existing audit hash was changed.

Actual directed verification used the same test in two separate Python 3.12.16
processes, with no SDK staging, Python socket audit denial and the existing macOS
deny-network sandbox: isolation flag **0: 1 passed in 0.53 seconds**; isolation
flag **1 (`-I`): 1 passed in 0.27 seconds**. Each reported one existing third-party
exchange_calendars/NumPy deprecation warning. Targeted Ruff lint/format and diff
whitespace checks passed. Default describe independently remained inert and
reported the unchanged aggregate source digest
`df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059`.

The same independent reviewer confirmed this bounded test correction under dual
network denial: ordinary flag 0 **1 passed in 0.56 seconds**, isolated flag 1
**1 passed in 0.57 seconds**, each with the same existing third-party warning.
The exact prerequisite/source-pin checks and canonical/TTY sentinels remain; no
case is skipped. Independent Ruff/format/diff checks passed, and default describe
confirmed the unchanged aggregate digest. The corrected test fingerprint is
`88c878d2248a386713040874c821f99a1c95a905717e705d363c88f32eabedd5`.
The previously reviewed production bytes remain unchanged.

No full-suite rerun or repaired remote CI success is claimed here. A new
pushed-HEAD CI run is required before reporting the CI failure resolved remotely.
The developer has not committed or pushed this test/documentation change,
accessed real private state, or contacted a Broker.

## Owner workflow and successor integration completed (2026-11-21)

This increment is based on candidate commit
`51c53bb49b4ba1758770d8819c68ac2d072acaf1` in the same dedicated B worktree/branch.
It now provides a complete default-disabled Owner path: original-history import
and assessment, exact offline controlling-TTY closure, fresh successor terms,
atomic claim/initial reservation in the original canonical Slot, new cash/quote
acquisition, final exact order consent, and the existing one-use BUY issuer/native
persistence. No real action was performed while implementing or verifying it.

`tools/ibkr_paper_buy_workflow.py` has no canonical-root, fake transport, approval
file, stdin authorization, environment authorization, reconnect or retry option.
Default/describe only reads the repository source inventory. Action modes require
the exact separately reviewed source digest before private-state access or TTY.
Closure cannot connect; a subsequent new process needs its own fresh terms and
runtime consent. Account/client/contract metadata, identity, SDK default, source
inventory and history artifact manifest are prepared automatically. Actual limit,
fee reserve and maximum-risk decisions remain fresh Owner inputs. Historical
prices, identities and approvals are never reused.

The new successor Store adapter appends into the original Slot, preserving the
original header, history and closure. Claim, new header and initial reservation
commit together before transport creation. Original Slot/client leases remain
held through execution and teardown. Every nested core transition is reprojected
before append and again on recovery. Inspection reports the current successor
reservation as retained, separately from the original reservation's release.
Any occupied successor, including a pre-send failure or interrupted/unknown/partial
outcome, blocks another attempt. The old launcher's exists gate is unchanged.
No new ledger, order encoder, cash/quote rule, fee reducer or native parser was
introduced. Existing risk, Kill Switch, expiry and physical-write guards remain.

History manifest V2 enumerates original artifacts, explicitly not PDF pages.
Import contains no approval/premises field. The TTY presents all proposed human
attestations and exact hashes; original documents are re-read after consent and
must still match. Owner inspection of every page, actual account/timezone/scope,
all clients/manual orders and executions remains essential. No arbitrary export
format is assumed to prove completeness, and broker_history_verified remains
false. The root agent's separately performed immutable in-memory inspection found
the actual historical shape compatible with the unchanged strict legacy verifier;
this development agent never accessed that actual Slot, lock or private material.
See `IBKR_PAPER_BUY_HISTORY_COMPATIBILITY.md` for that attributed investigation,
exact required UTC bounds and official history-access limits.

Actual implementation verification used Python 3.12.16 and the pinned official
SDK 1052.1 through the existing verifier, with Python socket audit denial inside
the macOS deny-network sandbox:

- Final focused/affected core: workflow, pre-send candidate, BUY core, financial
  and diagnostics files: **210 passed in 79.54 seconds**. This includes 38 new
  workflow cases and the 172 prior candidate/core cases. Eight warnings concern
  the existing and new child-exit tests' fork in a multithreaded process; all
  before/after-commit child-exit assertions completed successfully.
- Affected unchanged wire suite after the shared core/runtime refactor:
  **32 passed in 101.80 seconds**. No full repository suite or remote CI result
  is asserted for this uncommitted increment.
- New processes use the actual production launcher's argument/source/canonical/
  SDK/real controlling-TTY/core chain. Only an external harness substitutes the
  explicitly synthetic root and FakeSocket. Separate processes create a legacy
  failure, close it, then obtain fresh terms/consent and send one synthetic BUY
  with native fill evidence. Another run delivers a real terminal Ctrl-C before
  final approval; the successor remains NOT_SENT and retains its reservation.
  A process with no controlling terminal cannot approve with forged stdin text.
- Other cases cover original-file replacement during review, decline/timeout/
  interrupt, missing cash, wrong account, partial physical write, unknown/partial/
  conflicting Broker outcomes, single-use claims, concurrent contenders, changed
  clients, old-core create rejection and atomic claim/reservation on process exit.
- Initial workflow verification found argparse accepting the prefix `--approve`
  as an abbreviation for the source-selection flag. The launcher now explicitly
  disables abbreviation; the final suite verifies forbidden approval/root/fake
  flags reject. That initial run was 19 passed/1 failed, not an accepted result.
- Whole-worktree Ruff lint passed; format check reported **333 files already
  formatted**; `git diff --check` passed. Repository `uv.lock` was not changed.

The same independent Astra High reviewer separately accepted the incremental
boundary after source freeze: **161 passed in 82.57 seconds**, including workflow,
legacy-candidate/BUY compatibility and 15 external adversarial cases, with eight
fork warnings. After tightening the external probes' exact diagnostic assertions,
their **15 cases passed in 2.63 seconds**; those are not added to the 161 count.
Independent real-TTY/FakeSocket subprocess and no-TTY forged-stdin cases passed.
Nine-file Ruff/format and diff checks passed; all nine source/test/harness hashes
matched the frozen implementation. The reviewer reported no unresolved blocking
finding in the increment, while expressly withholding Owner runtime authority
and Broker-history authentication.

The independently matched protected aggregate source digest is
`df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059`.
`IBKR_PAPER_BUY_OWNER_WORKFLOW_V1.md` supplies concrete default, assessment,
closure and separately authorized successor commands with that exact pin and
the known conservative history interval. The earlier candidate audit and progress
records below remain intact and do not independently authorize the increment.
Changes remain uncommitted by the developer; no push, PR update, merge, install,
real --execute invocation, real closure, Broker/TWS action or spending occurred.

## Pre-send candidate independent review completed (2026-11-21)

The separate Astra High reviewer accepted the final frozen candidate within its
documented offline library scope, after the same-branch P2 causal-timing fixes.
Independent validation: **178 passed in 10.54 seconds** (172 focused/core plus
six external adversarial cases), four existing fork warnings, targeted Ruff and
format checks and diff whitespace check passed. See
`IBKR_PAPER_BUY_PRESEND_RESOLUTION_AUDIT.md` for exact reviewed hashes, findings,
trust limits and activation blockers. Earlier pending-review statements below
are chronological records superseded by this entry. No real Slot closure,
successor execution integration, deployment or Owner runtime approval occurred.
Candidate PR/CI delivery is recorded separately in the PR; baseline #78 CI is
not reused as a candidate CI result.

## Offline pre-send resolution candidate (2026-11-21)

Developed on `feature/paper-buy-presend-resolution` in the separate temporary
worktree, based on `6304758552ed675e48f466e1dad4dd2b5c478b89`. Added a narrow
legacy V1 NOT_SENT/CONFLICT acquisition-failure verifier and offline candidate
resolution API. It reuses StateStore and the original client lease, parses all
retained wire framing, compares every allowed request against the pinned official
SDK encoder, and replays Classic/Protobuf callback sources exactly. Missing or
partial evidence, prepared/consumed approvals, any possible send, native evidence,
order/fill activity, conflicting state and active ownership all block.

Original historical Broker orders/executions sources require explicit Owner
page-by-page adjudication with exact account, complete historical/all-client
scope, continuous attempt coverage, complete page inventory and zero activity.
The manifest is a human review transcription, not a claimed IBKR export format.
The program does not authenticate arbitrary original reports: eligibility is
explicitly UNDER_OWNER_HISTORY_REVIEW and broker_history_verified stays false.
No current empty orders snapshot, hash or boolean becomes independent proof.
If this manual adjudication boundary is unacceptable or the necessary historical
evidence is unavailable, actual resolution remains BLOCKED. The original source,
deployment and capture completeness must also be explicitly reviewed.

Only after exact separate closure approval can the candidate append a terminal
resolution and atomically release the original reservation once. Original header,
entries and amounts remain preserved. A subsequent, separately approved identity
claim is single-use in the same Slot, with a new session/key and approval nonce
issued after closure; it grants no execution authority or cash admission. The old
launcher exists gate is unchanged, and no new launcher or approval UI is enabled.
No real Slot, lock, private Proposal/Evidence, Broker or TWS was accessed; no real
resolution, --execute invocation, order, cancellation, deployment or retry occurred.

Actual synthetic verification used Python 3.12.16, the committed uv.lock and
official local SDK 1052.1. `uv sync --locked --offline` succeeded without spending.
The first nested Seatbelt launch was denied before execution; the approved retry
ran the same deny-network sandbox command. Every pytest command below ran through
`tools/verify_ibkr_supervised_lifecycle.py`, which installs a socket-denying audit
hook, inside `/usr/bin/sandbox-exec -f /private/tmp/alphaforge-paper-buy-offline.sb`:

- Final focused + affected core: `tests/test_ibkr_paper_buy_presend.py`,
  `tests/test_ibkr_paper_buy.py`, `tests/test_ibkr_paper_buy_financial.py`, and
  `tests/test_ibkr_paper_buy_diagnostics.py`: **154 passed in 8.90 seconds**.
  Four Python deprecation warnings report fork from a multithreaded process;
  the four actual child-exit tests completed and verified pre/post-commit state.
  Coverage includes 68 new Classic/Protobuf scenarios, concurrent resolvers,
  one-time release, repeated/conflicting approval, source mutations, history
  failures, active locks, and dangling native evidence blocking successor claims.
- Affected pinned-SDK wire integration: `tests/test_ibkr_paper_buy_wire.py`:
  **32 passed in 102.17 seconds**. This suite ran before the final narrow native
  sidecar check, which is covered by the final focused suite above.
- Whole-worktree Ruff check passed; Ruff format check reported **325 files
  already formatted**. `git diff --check` passed. No full-suite or CI result is
  asserted. Earlier 23/118/150-test intermediate runs also passed; the results
  above describe final focused coverage rather than accumulating those counts.

See `IBKR_PAPER_BUY_PRESEND_RESOLUTION_V1.md` for the closed transition grammar,
manual evidence trust boundary, global Slot/claim semantics and external blockers.
Independent Astra High review is being arranged separately; these implementer
results do not assert independent acceptance or Owner approval. Changes remain
uncommitted; no push, PR, merge or real-environment installation was performed by
this development task. Zero spending and the existing Phase 1/BUY restrictions
remain unchanged.

##### Independent review timing remediation (2026-11-21)

The independent reviewer identified P2: callback source equality and internal
monotonic ordering did not prevent callback timestamps predating their wire
packets. A synthetic probe with zero callback timestamps (except teardown) passed
the prior candidate in both Classic and Protobuf form. The implementation now
requires connectAck to follow acquisition of the complete handshake and every
application callback to follow acquisition of its packet's final wire fragment,
including callbacks captured before the expected summary-failure exception.
Six new negative cases cover handshake, application and combined timestamp
contradictions in both encodings. Under the same pinned-SDK/Seatbelt/socket-audit
denial harness, focused plus affected core tests passed: **160 passed in 8.29
seconds**, with the same four fork deprecation warnings. Whole-worktree Ruff
lint/format (325 files) and diff whitespace checks passed. The unchanged wire
suite was not rerun for this bounded offline replay change. Independent P2
reverification and the separate recovery-evidence review remain pending; no
independent acceptance is claimed.

The coordinating agent separately verified baseline main commit
`6304758552ed675e48f466e1dad4dd2b5c478b89` and post-merge #78 push CI
[run 44895125225](https://github.com/liltonyli/AlphaForge/actions/runs/44895125225):
success, both jobs passed. This is the baseline's CI result, not candidate B's CI
or any runtime/deployment approval. No real Slot or Broker was accessed by this
development/remediation work.

The same independent P2 review also reproduced a server handshake appearing
before API hello and initialization callbacks delayed past subsequent requests.
The final fix now enforces the complete source control-flow order: API hello
completion, entire handshake, startApi begin/completion, connectAck; initialized
account and next-ID callbacks before account-summary request begin; and subsequent
callbacks after market-data request completion. Per-packet receive-time lower
bounds remain, including on the expected failing callback; negative wire
monotonic timestamps reject. The first test variants moved only one fragment of
a fragmented packet, so two and then four new negative cases rejected earlier
with `presend_frame_bound` rather than the intended temporal diagnostic. Corrected
fixtures now move each entire fragmented packet while preserving valid framing
and increasing acquisition clocks. No production relaxation was made for them.

Final focused plus affected core verification: **172 passed in 9.90 seconds**,
with the same four fork deprecation warnings, under the same pinned-SDK and dual
network-denial harness. This includes 86 candidate tests and 86 existing core
tests. Ruff lint/format (325 files) and whitespace checks passed. The unchanged
32-test wire result above remains the affected integration evidence; no redundant
wire rerun is asserted. Final source/tests are frozen for independent review;
the same reviewer has not yet issued final acceptance. Recovery SDK requirements
were not expanded: reconstruction of a fabricated resolution with arbitrary
local Python and a fully rewritten journal/approval remains outside the explicitly
documented trusted local Python boundary, as confirmed by the reviewer. This
does not claim authenticated Broker history or enable a new issuer.

## Paper BUY consent fix PR delivery (2026-11-21)

Published PR #78: https://github.com/liltonyli/AlphaForge/pull/78 from
fix/paper-buy-consent-diagnostics to main. The reviewed/tested implementation
commit is aa397455c2f94e2d1901aae8b250a2f9e4d9c52f. This follow-up changes only this
progress record; the five independent-review fingerprints and protected source
digest remain unchanged. Initial GitHub workflow/status connector reads for that
commit returned empty lists, so no remote CI success is inferred. Subsequent
remote status is reported on the PR and in the handoff, with its checked head.

Final local acceptance: 118 focused pinned-SDK tests passed, zero skipped;
425 affected generic regression tests passed with seven opt-in skips, and all
seven skipped SDK cases passed separately. Ruff lint/format and whitespace passed.
Canonical Slot/.lock hashes and mtimes, sidecar/native absence, and original
workspace changes were preserved. No full local suite, deployment, new execution
authorization or GitHub merge was performed. The existing Slot and missing cash
evidence still block another BUY. See the diagnosis and independent review above.

## Paper BUY targeted failure diagnosis and consent repair (2026-11-21)

Created isolated branch fix/paper-buy-consent-diagnostics at merged baseline
025cbb5. Preserved both historical Owner deployment and primary workspace edits.
Read canonical bytes into memory only; no canonical SQLite open, lock acquisition,
write, deletion, reset or rename. Slot and .lock now exist; WAL/SHM/rollback journal
and native database/sidecars are absent. Schema, hash chain and checkpoint
projection pass. Local state is NOT_SENT/CONFLICT, approval_consumed=false and
broker_acknowledged=false, with full principal/fee reservations retained.

Retained account-summary callbacks omit SettledCash. Offline projection reproduces
buy_summary_end at AccountSummaryEnd. This confirms the recorded acquisition
failure, not the exact cause of the earlier premises stop or every reported later
invocation. The original 10-second premises deadline is confirmed in deployed
code; missing timed transcripts leave timeout/mismatch/interruption unresolved.
No send declaration/placeOrder/order acknowledgment is recorded. This is local
evidence, not independent proof of Broker nonreceipt. Current existing-slot gate
blocks further attempts. Source/Proposal/permissions/SDK/client-binding checks
passed offline; the current lease snapshot showed no open process. No permission
or future/global client availability is inferred.

Changed only the premise input window to 60 seconds and added fixed, allowlisted
failure stages/codes. Final 20-second order confirmation, approval/evidence expiry,
Risk, cash, Kill Switch, idempotency, reservations and persistence remain intact.
Missing cash still blocks; no retry, reconnect, extra approval or rearm is added.
Candidate source digest is d36991086afde035873855fe5b1f8bf168b6692cf2f34b45aa5e4bbff7cca346.
It is not deployed or accepted for a real connection. Full details and remaining
Owner blockers: IBKR_PAPER_BUY_FAILURE_DIAGNOSIS.md.

Independent gpt-6-astra/high delta review found no final blocking safety finding;
actual scope, checks and fingerprints are in IBKR_PAPER_BUY_CONSENT_AUDIT.md.
The initial exact-ValueError type check failed to classify ObservationError;
fixed using isinstance with the same exact-string allowlist. Initial pinned
selection: 110 passed/8 failed. The next run: 117 passed/1 failed, exposing only
an incorrect new test expectation about durable approval consumption. Corrected
the assertion to the unchanged engine's pre-declaration behavior; the reviewer
confirmed that single test correction statically. Final pinned-SDK focused verification: 118 passed, zero skipped in 102.12s
under OS/Python network denial. This includes all consent and state-preservation
cases plus BUY financial/core/native-wire regression.

Actual completed checks: locked offline uv sync installed 41 locked packages;
first cache lacked pyarrow, then the existing complete cache succeeded with no
lockfile change or download. New diagnostics tests passed 24 cases (also
independently reproduced). Affected lease/terminal/persistence/reconciliation/
admission/crash regression: 425 passed, 7 explicitly skipped, one existing
third-party deprecation warning in 10.33s. The seven pinned-SDK cases were then
run separately: 7 passed, zero skipped in 0.58s. SDK runs used macOS network denial
plus Python socket denial; generic regression used Python socket denial. A nested
sandbox launch initially failed before tests; reviewed execution of the same
network-denied command succeeded. Ruff lint/format and diff whitespace passed.
No full repository suite is claimed locally. Canonical bytes/mtime and sidecar
absence were rechecked unchanged after testing.

No execution CLI, Broker connection, order/cancellation, TWS modification, Live
Trading, paid service or merge was performed. The spent Owner authorization is
not renewed. V1 cannot retry while the Slot exists, and the upstream reason for
missing SettledCash remains an external diagnosis blocker.

# Progress

## PR #76 final main-base delivery preparation (2026-11-18)

Fetched origin/main and the original execution branch. GitHub main is
74cf496eac271aa610a754af259202d35d60fa2d (merged financial PR #75); GitHub PR #76
now targets main and reported mergeable=true before this change. The feature
branch started at 1225c1e0265544b258ead2db550b827ca79a4124 with no local edits.

Restored the standard pull_request branches: [main] trigger, removing the
transient financial-branch trigger. The workflow now equals current main.
The resulting PR file scope contains only the BUY execution implementation,
its reviewed shared SDK frame-limit extension, launcher, tests, runbook, audit
and progress documentation. No financial-contract files remain in the PR diff.

No audited production code, test fixture or acceptance report was changed.
All three final financial artifact hashes and all seven final execution artifact
hashes match their existing independent audit records, including the final
exchange/multiplier supplement. Production files also match the previously
published execution head byte-for-byte. There is no new safety boundary and
no repeat Astra audit was requested or performed.

Actual final-delivery verification: 126 targeted core/runtime/wire/lease tests
passed in 2.53 seconds under a Python audit hook denying all real socket events;
one existing third-party deprecation warning remained. Repository Ruff check
and format check passed (311 files), as did git diff --check, exact diff-scope
assertions and workflow equality with main. Final main-based GitHub CI must
complete on the pushed delivery head; its actual result will be reported after
publication, not inferred here. The original main worktree's local progress edit
and all five historical stashes remain preserved. No Broker connection, order,
TWS setting change, deployment, purchase or GitHub merge occurred.

## Paper BUY V1 GitHub delivery published (2026-11-18)

Published implementation commit df92d96608801fd2a6ac05aee898a27d7d871e53 as
PR #76: https://github.com/liltonyli/AlphaForge/pull/76, stacked on the separately
accepted financial-contract PR #75. Both PRs remain open and unmerged. Final
independent execution acceptance includes the exchange/multiplier supplement;
source digest reported by the inert launcher is
0d4ec82625f456db517be1ffa07d854b1fb17015aeedf7f661542f0839fbdabc.

The initial publication's execution CI is pending at this record; financial PR
CI run 44472561790 is successful. CI targets the explicit stacked base branch.
No audit finding remains open in the accepted software boundary. Real execution
still requires owner acceptance of the reviewed source/deployment, separate TWS
settings approval and inspection, a valid fresh Paper/account/quote/contract/cash
observation and personal exact per-order terminal approval. Those runtime checks
are not performed or implied by this delivery. Native fee finality and unknown
external liabilities remain unproved; reservations never automatically release.
The full first-order procedure and recovery-only inspection command are in
IBKR_REAL_PAPER_BUY_V1.md. No Broker connection, order, merge or paid operation.

## Paper BUY V1 directed verification and review closure (2026-11-18)

Independent Astra/high execution review accepted the default-disabled software
boundary after fixing all identified findings. Its final main matrix passed
89 tests in 101.64 seconds; additional final core tests passed 22, terminal-order
sequence passed 1, and existing runtime/wire/lease regression passed 104. The
review report records exact hashes, closed findings and technical-review limits.
The final native-contract exchange/multiplier equality improvement also received
supplementary independent ACCEPTED: its new test and normal complete flow passed
2 tests, with official protobuf field presence independently checked. Updated
exact hashes and scope are recorded in the execution audit report.

The required Account Positions/bootstrap/acceptance regression now passed all
162 tests in 20.49 seconds under macOS network denial plus Python socket denial
and a synthetic credential-read denial canary. The earlier canary harness failure
was corrected without changing the product. All 30 actual-SDK Wire checks passed.
Repository-wide Ruff check/format and git diff --check passed. All five historical
stashes were inspected by changed path: each contains only docs/PROGRESS.md.
Their hashes and original worktree edits remain unchanged.

Financial PR #75 CI is successful. Execution PR/CI publication remains the next
software delivery step. All findings and synthetic verification are independent
of real Broker authorization. No real connection, Paper order, TWS configuration
change, deployment, paid purchase or GitHub merge occurred. The runbook identifies
concrete remaining owner checks and one-shot foreground-terminal operation.

## Paper BUY V1 issuer and offline integration milestone (2026-11-18)

The independently accepted financial contract is commit 031b224 and PR #75:
https://github.com/liltonyli/AlphaForge/pull/75. Its exact-head CI run
44472561790 completed successfully. No merge occurred. Financial acceptance
records 246 tests plus 16 independent boundary probes; D2/D4 remain INDETERMINATE.

Implemented a separate default-disabled owner-terminal BUY entry, fixed durable
slot, per-order digest approval, native observations, exact SDK payload guard,
physical-write expiry/Stop/source checks, immutable risk reservations and
recovery-only checkpoint replay. Existing read-only allowlists remain unchanged.
Reused official SDK/Wire, StateStore, DispatchControl, native journal and native
reconciliation. Added offline --inspect-state and a concrete first-order runbook.
CI also targets the financial branch so the stacked execution PR can be checked.

Initial complete pinned-SDK/FakeSocket new matrix: 87 passed in 91.57 seconds,
including actual orchestration, partial/full execution, duplicate/conflicting
fees and missing responses. Subsequent new tests cover late activity, close
faults, Submitted-to-Cancelled, checkpoint corruption and decimal context. Latest
pure financial/core checks: 62 tests (40 financial, 22 core) passed in separate
focused runs. Final independent execution review and final matrix are pending.
Shared actual-SDK Wire verifier: 30 passed. Native/account/recovery initial
selection: 310 passed with 64 SDK-fixture skips; those skips are not passes.
The correctly provisioned Account Positions selection initially had 161 passed
and one missing OS-denial canary harness failure. A rerun with the required
macOS network/credential-canary denial is in progress. No product workaround.

Locked uv sync completed with Python 3.12.16 and unchanged uv.lock after the
sandbox's missing cache/DNS prevented initial attempts; only free locked package
downloads were used. Ruff check/format and git diff --check passed. The offline
launcher reports DISABLED and broker_connected=false. No actual TTY consent,
Broker socket, order, paid service, installation, merge or new real Attempt.
Original main worktree/progress edit and all five stash references are preserved.

## Paper BUY V1 financial boundary implementation (2026-11-18)

Verified GitHub main at 79d342757884aee07fa43dabd6171685ca6fb718 using the
connected GitHub API. Created feature/ibkr-real-paper-buy-v1 in an independent
worktree. Original main at c7cd150, its uncommitted progress and all five stash
references remain untouched. Added a separate observed-cash Paper planning
contract; old D2/D4 and read-only gates are unchanged. Initial synthetic focused
verification: 33 passed. Locked offline sync lacked cached pandas; verification
used the existing Python 3.12 environment with this worktree source. Independent
Astra/high financial design review completed; implementation acceptance pending.
No Broker connection, order, installation, merge or spending occurred.

## Owner acceptance isolated-import defect and minimal repair (2026-11-18)

After merged PR #73 was imaged and installed, the owner reported the fixed
acceptance command failed before displaying its TTY phrase. Read-only diagnosis
with the exact installed -I -S -B interpreter passed installation_binding but
failed importing OperatorTerminal with ModuleNotFoundError: pandas. accept_main
added only artifact/src; activation_io transitively imports observations and the
backtesting package, which imports packaged pandas. The image contains the correct
dependency bytes, but the entry omitted image/dependencies from its import path.

This is a reproduced production startup defect. Prior in-process tests and the
installed verifier preloaded dependencies and therefore missed it. No owner receipt,
schema-2 release, Claims or Attempt was generated; no actual TTY retry, Broker
connection or order occurred. Installed code/DMG and original failed state are
preserved; no environment workaround or in-place patch was applied.

Minimal isolated-branch fix: after complete image verification, add exactly the
same fixed source/dependency paths already used by the runtime entry. No request,
authorization, TTY, publication, policy or scope enforcement changes. New regression
starts a fresh -I -S -B child without pytest/app/dependency modules, substitutes
synthetic custody only, and stops via audit hook before opening /dev/tty. It checks
dependency origins and absence of runtime Gate import, sockets and records. It
fails on the unchanged source and passes the fixed source. Real installed-runtime
read-only import probing also succeeds with the proposed fixed paths; this does
not claim a real acceptance or a patched installation.

Actual checks: 38 acceptance tests passed; 162 affected pinned-SDK/FakeSocket
Account Positions/bootstrap/acceptance tests passed in 23.31s under OS/Python network
denial. Initial failing regression and original failure diagnosis are preserved.
No M1-M6 or historical full audit rerun. Ruff/format checks pass for changed files.
New source digest: a1c77ba621f89568e24c1bb3620096a8a3540f73276c42317dcdb0c086685d16.
Separately delegated Astra/high directed review found no actionable findings and
independently ran the new isolated regression: 1 passed in 1.03s. Exact hashes,
original log/JUnit locations and verification limits are recorded in
docs/IBKR_ACCOUNT_POSITIONS_ACCEPTANCE_IMPORT_AUDIT.md. New-image verification
must check this import path in a fresh isolated process without preloaded packages.
CI and human merge precede a matching new image; current owner
acceptance remains BLOCKED and must not be retried on the unmodified installed image.

## Explicit owner deployment acceptance candidate (2026-11-18)

Resolved the source-level role mismatch behind the Account Positions deployment
acceptance deadlock. The old reviewer string and review hash proved correspondence,
not independent identity, while the inherited contract required an externally
authenticated installed-deployment decision absent from the retained candidate-only
review and installer PASS. No old record or report was reinterpreted as that decision.

The isolated fix/account-positions-owner-acceptance branch introduces an explicit
SINGLE_USER_OWNER_ACCEPTED_PAPER_READONLY receipt and exact schema-2 release.
The fixed accept-deployment.py entry uses the same manifest-bound Bootstrap bytes,
checks the full installation and retained software/image/boundary review evidence,
then requires a fresh foreground controlling-TTY owner response. Exclusive sealed
receipt publication preserves the full binding, honest provenance, statement,
timestamps and original response. It neither creates Claims/Attempt nor calls the
runtime Gate. The normal Bootstrap separately validates the receipt plus existing
fresh Claims/Attempt before installing anchors; final per-attempt TTY remains.
Old reviewer/ACCEPTED schemas fail closed. The owner is explicitly custodian, not
an independent reviewer. Native allowlist, session/lease, expiry/consumption,
Kill Switch/revocation, cleanup and trading prohibitions are unchanged.

Actual offline checks: 161 focused tests passed in 26.48s with pinned SDK 1052.1,
FakeSocket, OS network denial and Python socket-event denial; 355 affected historical
bootstrap/real-gate/first-connect/lease tests passed in 52.05s. One existing
multithreaded os.fork DeprecationWarning was emitted. The initial combined run
had 486 passes then a historical unsafe-parent test failed under the private macOS
temporary root; preserved that result and reran using /private/tmp as required by
the historical test. No historical implementation/test repair or full-suite rerun.
Changed Python files pass Ruff lint/format; git diff --check passes.

The executable procedure is docs/IBKR_ACCOUNT_POSITIONS_OWNER_ACCEPTANCE.md.
Independent delegated gpt-6-astra/high review of the changed trust boundary found
no actionable security findings and independently ran 62 synthetic boundary tests
under OS/Python network denial (all passed). Exact reviewed hashes and provenance
limits are in docs/IBKR_ACCOUNT_POSITIONS_OWNER_ACCEPTANCE_AUDIT.md. New source
digest: 01a081d96bd41b3646d63c6dd0ad6c3119a25c576394e45c427d6fa3cb77212c.
This is source review, not human identity authentication or image acceptance.
PR CI and human merge remain required for this changed candidate.
After merge, build/verify a matching new image and obtain actual
owner acceptance of that deployment; the old image cannot represent changed source.
Original installation, main worktree progress edits, stash and historical evidence
are preserved. No real acceptance receipt, Claims, Attempt, TTY response or Broker
connection was generated. TCP/retry/reconnect/orders remain zero. This changed
contract does not inherit authorization to connect the new version automatically.

## Account Positions V1 GitHub delivery preflight (2026-11-18)

Owner authorized committing the existing feature branch, pushing it and opening
one PR, with no merge, deployment, Broker connection or historical Attempt reuse.
Remote main was verified as `53c0b45793dfb094b04e0f7f0cd0cd61edb5f674`;
no remote feature branch or existing PR was found at preflight.

Reviewed all 12 delivery files and matched the production artifact digest to the
directed-audit record: `91c353421c798db2a908442d4e82d6cf2edf6a249660e523345da4909bbbdf42`.
AP-AUD-01's explicit unsafe-parent fixture and audited bootstrap/negotiation fixes
are present. No production code changed during delivery. Method/argument/message
allowlists agree with the design and synthetic tests; macOS production guards
remain intact. Added content contains no real account IDs, credentials, private
approval/raw evidence or deployment keys; account literals are fictional fixtures.

Actual delivery verification: locked offline dependency sync succeeded; full
SDK-free pytest completed with **7182 passed, 659 skipped, 2527 warnings in
206.55s**. Warnings are exchange_calendars/NumPy deprecations. Opt-in SDK skips
are not passes; previously recorded pinned-SDK runs were not repeated for this
unchanged source digest. Ruff lint passed, format check passed (296 files), and
git diff --check passed. GitHub CI has not run at this pre-commit milestone;
the PR and final delivery report will carry its actual status.

The main workspace's existing PROGRESS edit and four historical stashes remain
untouched. No V2 installation or historical evidence was modified. New immutable
image/manifest and installation acceptance, authenticated independent deployment
review, a fresh unused Attempt and new owner approval for exact real Paper
collection remain outstanding. Funding, execution, trading and SELL authorization
remain false. Software delivery does not grant Broker authority.

## Account Positions V1 software verification and directed audit (2026-11-18)

Completed the module and one independent Astra High directed security audit.
No unresolved exploitable product-security blocker was found; recommendation is
acceptance as a default-closed software candidate, not deployment/run approval.
The reviewer reproduced and verified repair of a new unsafe-parent test that
assumed macOS temporary-directory permissions. Final code rejects duplicate
bootstrap callbacks and verifies unknown-version native negotiation binding.

Actual final verification: new profile pinned SDK/FakeSocket under explicit OS
network/credential denial and Python socket denial: 99 passed (20.90s). Historical
R1 V2 pinned gate/first-connect regression: 258 passed (38.56s). Affected generic
regression: 886 passed, 357 explicit SDK skips (4.03s), one existing NumPy warning.
Ruff lint and format passed (296 files); git diff --check passed. Reviewer separately
ran 59 passing SDK-free tests, 64 SDK skips and diff whitespace verification.
No Linux CI claim is made. Earlier missing-isolation/canary/temp-root failures
were resolved for the final runs, not counted as passing evidence.

Final audited source artifact SHA-256:
`91c353421c798db2a908442d4e82d6cf2edf6a249660e523345da4909bbbdf42`.
See IBKR_ACCOUNT_POSITIONS_V1_AUDIT.md for exact audit scope, finding, verification,
limitations and single-module PR description. Changes remain on the independent
local branch, uncommitted/unpushed; no PR/merge or installation was performed.
Independent new-image/installation acceptance and a fresh owner-approved Attempt
are still required. No Broker connection, real Paper operation, spend, order,
Funding Admission, Paper Execution or SELL Authorization occurred.

## Account Positions V1 software candidate (2026-11-18)

Base origin/main is `53c0b45793dfb094b04e0f7f0cd0cd61edb5f674` after fetch.
Independent branch/worktree: `feature/ibkr-account-positions-v1`,
`/private/tmp/alphaforge-account-positions-v1`. The original dirty PROGRESS file,
four historical documentation stashes and existing worktrees were preserved.

Implemented a separate default-closed account_positions_v1 purpose, native
Summary/Positions completion, exact method/message/argument/payload allowlist,
sealed approval and independent R1-style deployment/attempt records. Reused
SDK/Bridge/reducer partial validation, lease, wire cleanup and verified evidence.
No order completion is synthesized; no funding, execution or sell authority.
The new fixed bootstrap uses R1-AccountPositions-V1, never the V2 installation.

Actual preliminary verification: locked offline uv sync succeeded; pinned SDK
FakeSocket focused run passed 86 tests. Affected SDK-free regression passed 861,
skipped 345 (explicit opt-in SDK tests), with one existing NumPy deprecation.
Initial checks exposed test-harness prerequisites (temporary parent modes and
OS-denied canary); these were reported and the regression was rerun with its
required unsafe-parent fixture path. Final added adversarial tests, OS-denied SDK
regressions and independent Astra High directed audit are pending at this entry.
No new image or accepted deployment exists; no real Broker operation, spend,
merge, order or trading authorization occurred. See IBKR_ACCOUNT_POSITIONS_V1.md.

## V2 local Git delivery preparation (2026-11-17)

Owner authorized one local commit only. Verified exactly seven delivery files:
the six source/test/runbook files are byte-identical to the independent targeted
acceptance snapshot; this progress file is a separate historical milestone summary
explicitly outside that software snapshot. All 137 source artifact hashes still
match the accepted aggregate. No accepted code or runbook was edited for delivery.
Added-content checks found no private account identifier or credential pattern;
only the seven explicit source/test/document paths are to be staged. Original
V1/V2 private manifests, independent decisions and verification logs remain outside
Git, with no runtime artifact or private record added. Existing test results are
retained; no tests or independent audits were repeated. A single PR delivery is
locally prepared, pending separate push/PR authorization and future CI. No remote
write, V1 installation operation or Broker access is part of this milestone.

## R1 connection-local order-binding contract V2 (2026-11-17)

Implemented the owner's expressly authorized minimum contract correction on
local branch `fix/r1-connection-binding-contract-v2`, based on merged main
`8b7212a7744da8686f9d6ed41b35e65de660e0d2`. Preserved all preceding uncommitted
installation/preflight entries. No push, merge, production installation or new
module. The intended guarantee is that this R1 connection cannot initiate order
binding; the prior global automatic-binding OFF assertion had no independent UI
proof and is not manufactured.

Only two production files change: the real config gate and fixed bootstrap.
Policy V2, claims schema 2 and real scope 5 bind
`NONZERO_CLIENT_NO_BINDING_REQUESTS_V1` into claims, accepted deployment and
approval evidence, while `global_binding_state` is explicitly UNKNOWN. Existing
positive client-ID validation and strict native request/byte allowlists enforce
the connection-local property. V1 claims/issuer/deployment/release/attempt policies
reject; V2 has its own fixed installation path. The internal legacy preflight
boolean is documented as this connection's disabled binding capability, never
global OFF proof. Account identity, known-client check, original historical fences,
one-shot approval, cleanup/retention, Risk/Kill Switch and financial gates remain.

Two existing test files gain policy-version/mutation/old-record rejection,
native binding-method denial and UNKNOWN-preserving evidence cases. Actual final
affected verification: **432 passed, 0 failed/skipped, 39.63 seconds**, covering
test_ibkr_config_real_gate.py, test_ibkr_first_connect_unblock.py,
test_ibkr_config_readback.py and test_ibkr_config_evidence.py. Synthetic claims,
pinned SDK/FakeSocket, verified full OS network denial, Python socket denial,
credential-canary denial and source-write denial were used. Initial pre-collection
getcwd denial was fixed by permitting the literal working-directory read only.
First actual run: 431 passed/1 failed; the new old-shape test expected an internal
error instead of the unchanged sanitized parser error. Corrected only that
assertion and preserved both logs. Ruff lint/format passed for the four changed
Python files; git diff --check passed. No full-suite or remote CI claim.

V2 source artifact SHA-256:
`55c7eb7670b620c4982c6fc7f00e1cb69f049bd0d526069cba9cc78bfeb4a26f`.
All installed V1 receipt-pinned files were rehashed unchanged. Its image and
acceptance hashes are not applicable to V2; no new image/manifest, accepted-release,
review, attempt or real preflight was installed or generated. The old image is
not automatically disabled by workspace edits and must not be used as a V2
fallback. See IBKR_SINGLE_USER_READONLY_V2.md for the minimum replacement path.

One targeted independent Astra review of the changed policy concluded **software
Security Acceptance PASS**, with no new blocking finding. The reviewer separately
executed **27 passed, 231 deselected, 6.00 seconds** under the same OS/Python network
denial. The reviewer checked, but did not independently rerun, the full 432-case
affected selection. The decision binds the six final source/test/runbook hashes
and source artifact above, not an unbuilt V2 image or installed deployment.
Report SHA-256:
`9f75531dfff8b1659ee86fa49545a996ae6f3a336aff9c844bbf01a12dc3037f`.
Private report, logs, source hashes and handoff:
`/private/tmp/alphaforge-binding-v2-5ZWYe6kO/`.
First connection remains NO-GO pending a matching image and acceptance binding,
custodian-authorized replacement installation, fresh real claims and separate
one-time network permission. Funding Admission, Paper Execution and Live Trading
remain NO-GO. No real TWS connection, Broker settings change or order occurred.

## Reopened TWS local metadata confirmation (2026-11-17)

Owner supplied current Paper UI confirmation and TWS PID/listener observations.
Read-only OS recheck at 2026-11-17T09:47:18Z confirmed PID 5514, UID 501,
start time Tue Nov 17 01:41:45 2026 local, and executable
`/Users/tonyli/Applications/Trader Workstation/Trader Workstation.app/Contents/MacOS/JavaApplicationStub`.
The same PID owns the IPv6 wildcard `*:7497` LISTEN socket. The earlier absent
process/listener blocker is resolved for this snapshot; identity must be refreshed
before any short-lived authorization. This is no proof of IPv4 socket reachability
or network exclusivity; no connection probe occurred.

No established TCP 7497 connection or known API-client process was observed in the
targeted local inventory. No client-101 lease exists; the retained client-71.lock
has no observed open holder. Client 101 is a nonzero candidate with no observed
current local conflict, pending owner confirmation/reservation of known clients.
Remote availability and other-client history remain unverified. Installed
Bootstrap/release/review/manifest pins and permissions pass; image remains
read-only, private/evidence empty, and attempt absent.

Automatic-binding attestation remains UNKNOWN under the unchanged accepted
contract. The existing allowlist excludes reqOpenOrders/reqAutoOpenOrders but
does not prove whole-session binding OFF; no claim was weakened or filled.
Remaining blockers are known-client reservation/history confirmation and
resolution of that attestation's accepted scope/evidence, followed by separate
explicit first-connection authorization. No Bootstrap, attempt/preflight,
Broker socket, settings change, orders, tests or independent re-audit.
PRECONNECT PREFLIGHT remains BLOCKED; funding/execution/live remain NO-GO.

## Final preflight operator follow-up (2026-11-17)

Operator currently attests Paper session, TWS 10.50.1h, port 7497, Read-Only API
and localhost-only ON, reconnect resubmission and download-open-orders OFF, and
Master Client ID blank. These are UI observations, not native API authentication.
Operator reports no prior real AlphaForge connection/order/binding attempt, but
other-client inventory/history and automatic-binding OFF remain UNKNOWN.

Read-only OS recheck at 2026-11-17T09:36:46Z still found no local TWS/IB Gateway
process or TCP 7497 listener/connection. This conflicts with the reported active
UI and must be reconciled to the same machine/session before activation. No
client-101 lease exists; client-71.lock has no observed open holder. Neither
remote client availability nor a complete application/client-ID inventory is
established; 101 remains PROPOSED / UNVERIFIED.

Existing configuration-readback dispatch permits startApi and reqConfigProtoBuf
only, plus transport cleanup; operation and outgoing-message checks exclude
reqOpenOrders and reqAutoOpenOrders. Positive client IDs are enforced. This
supports no binding request by this accepted entrypoint, not global binding OFF.
The unchanged accepted claim still requires OPERATOR_ATTESTED_OFF and the original
review explicitly leaves automatic-binding UNKNOWN to be resolved. Official TWS
UI documentation describes negative IDs as numbering behavior, not a global
automatic-binding OFF switch. No such UI switch was identified; no instruction
to toggle negative IDs or send an API request was given. The scope clarification
already described in the readiness runbook remains required if attempt-local
non-binding is to satisfy that claim. PRECONNECT PREFLIGHT remains BLOCKED.
No tests, new audit, production change, attempt/preflight or Broker access.

## First real connection final preflight (2026-11-17)

**PRECONNECT PREFLIGHT: BLOCKED.** Read-only OS snapshot at approximately
2026-11-17T09:32:03Z found no TWS/Trader Workstation/IB Gateway process, no prior
TWS PID 96404, and no TCP 7497 listener or established connection. No Broker
socket was opened. Current operator confirmation of Paper login, build and API
settings was requested but not received during this check; earlier observations
were not reused as current claims. Automatic binding OFF and no unresolved prior
attempt remain UNKNOWN under the unchanged accepted policy. The negative-order-ID
setting is not accepted as evidence of binding OFF.

Installed receipt and seven pinned files remain unchanged. All 5,502 mounted
image entries match the manifest; read-only filesystem, canonical controlling
paths, ownership and private/trusted-file permissions pass. Private/evidence
directories remain empty and no attempt or real preflight exists. No client-101
lease file exists. Existing client-71.lock has no observed open holder; its
existence is not interpreted as proof of resolved history. Client 101 is only a
conditional proposal pending operator inventory/reservation and non-Master-ID
confirmation; no remote availability or global client exclusivity is claimed.

Existing STOP procedure remains available: signal only a future verified
Bootstrap PID/start identity with SIGTERM, retain all evidence, verify physical
close/reader stop/lease release, and do not retry, signal TWS or delete leases.
Exact server version is not required before the authorized handshake; accepted
219–226 enforcement remains in that attempt. No source change, tests, audit,
Bootstrap/image-runtime execution, settings change or Broker operation occurred.
Connection-authorization prerequisites are not yet satisfied. Funding Admission,
Paper Execution and Live Trading remain NO-GO.

## Single-user read-only file installation (2026-11-17)

**INSTALL PASS**, completed at 2026-11-17T09:26:39.733810Z. The project owner,
acting as Deployment Custodian, explicitly authenticated the existing independent
Astra High Security Acceptance PASS and authorized exact local file installation,
acceptance-record registration, read-only mounting and post-install verification.
This registers the existing decision; it does not issue a new independent review
or certify a real Broker connection. No source changes, re-audit or image rebuild.

Installed the accepted bootstrap, original review text, accepted-release record,
image manifest and durable DMG copy under the fixed current-user
`~/Library/Application Support/AlphaForge/R1-SingleUser-V1` directory. The original
review text was preserved byte-for-byte. The retained acceptance summary binds
audited commit `0d48a514b1fb3f209b11615b2a7861f1672970b0`; the prior preparation
verified the production artifact matches merged main
`8b7212a7744da8686f9d6ed41b35e65de660e0d2`.

Actual installation verification matched all 5,502 mounted manifest entries,
137 source artifact files, Python executable and 235 SDK source files plus setup.
UDRO format, exact image source/mountpoint and filesystem read-only state passed.
Trusted installed files are owner-held 0400 regular single-link files; private
directories are 0700, and controlling ancestors passed canonical-path, ownership
and non-group/other-writable checks. The mounted image remains read-only.
`private/` and `evidence/` are empty; no attempt or real preflight was created.
Neither Bootstrap nor the image interpreter/SDK was executed. No TWS connection,
Broker read, settings change, order or cancellation occurred.

Private verification receipt: fixed installation `custody/install-verification.json`.
Administrative verification and mount logs are retained at
`/private/tmp/alphaforge-install-approved-8XpQkb7Y`. Rollback is normal detachment
of this exact mount followed by preservation of the installation and records;
no forced detach, evidence deletion or automatic retry is authorized.

First real read-only connection remains NO-GO pending fresh real preflight,
client-ID/process/session/settings/history checks, separate explicit connection
authorization, a unique short-lived attempt and the original TTY approval.
Funding Admission, Paper Execution and Live Trading remain NO-GO.

## PR #70 Linux synthetic-fixture correction (2026-11-17)

Read actual CI #128 logs: three listener cases and two simulated Bootstrap
success/revocation cases stopped at unchanged macOS platform guards. Reproduced
all five under module-local Linux conditions on this Mac with OS network denial.
Only tests/test_ibkr_first_connect_unblock.py changes behavior: synthetic Darwin
views are local to the tested modules; original assertions remain, and a new
Linux rejection case proves no probe/install/socket operation is reached.
Production source/tools, runtime pins, issuer/approval checks and allowlists are
byte-identical to audited HEAD 0d48a514b1fb3f209b11615b2a7861f1672970b0.

Focused five plus Linux denial: 6 passed. Affected selection's confirming run:
432 passed. Ruff check/format and diff checks passed. Verification used synthetic
fixtures/FakeSocket and full OS/Python network denial; this is Linux-platform
simulation, not a native Linux CI pass. Initial affected run had one existing
cleanup/persistence assertion failure (431 passed); isolated check then passed,
and the confirming selection passed without code/assertion changes. Preserve
all logs under /private/tmp/alphaforge-pr70-linux-fixture-fix; no cleanup fix or
production-defect resolution is claimed. One local commit only, no push/PR edit,
CI rerun, deployment or TWS connection. Updated delivery awaits operator approval;
real-connect/funding/execution/live gates remain NO-GO.

## Single-user Paper read-only V1 candidate

Owner explicitly authorized a versioned single-user trust model replacing the
privileged PF/dedicated-UID/root-supervisor proposal. Continued the same candidate
branch from `b6c0a116a1ab959084c6e3d127973ee6ca5aa6fb`; main rechecked at expected
`c6f2d987cf2bc74835b5da6e5cceb814f44e7ac1`. Historical source/commits and private
evidence remain intact, including the immediately preceding host-capability report.

Implemented `single_user_paper_readonly_v1`, real scope v4, explicit absence of OS
network-exclusivity claims, and current localhost/download-open-orders attestations.
The fixed current-user Bootstrap requires a read-only complete image, actual
independent accepted-release record and a separate short-lived owner attempt;
old policy records reject. Retained both default-absent issuer/deployment anchors,
single-use TTY approval, exact process/account/session/client and native-version
bindings, allowlist, expiry/revocation, evidence and cleanup. Removed the proposed
PF helper and production Seatbelt/root prerequisites; no new module or service.

Focused new/affected policy, bootstrap, real-gate, readback and configuration-
evidence verification passed **411 cases in 33.64s**, under verified OS full network
denial plus Python socket denial. Initial 3 failing test-placement cases are
preserved and corrected; no unchanged M1–M6 re-audit or full-suite claim. Ruff
check/format and git diff --check passed. Final post-test formatting only added a
blank line. Runtime/dependencies/SDK match the prior inventoried bytes; no download
or lock change. Built and mounted a new UDRO candidate image: complete manifest
matched, write failed EROFS, relocated Python/SDK staging worked, and both default
gate and uninstalled bootstrap stayed BLOCKED. Temporary image was detached.

See [single-user policy and exact operator runbook](IBKR_SINGLE_USER_READONLY_V1.md)
and private `/private/tmp/alphaforge-single-user-v1-verification/`. Final local HEAD,
diff/image/file hashes and logs form one targeted acceptance package. Ready for
that review, **not independently accepted**, installed, or authorized to connect.
No accepted-release/real attempt/credentials/account contents were generated.
No push, PR, merge, TWS connection, order or configuration write. First connect,
Funding Admission, Paper Execution and Live Trading remain NO-GO.

## macOS deployment capability check (2026-11-16)

Preserved candidate HEAD `b6c0a116a1ab959084c6e3d127973ee6ca5aa6fb` and all
previous source/evidence. No product code changes, repeated suite/audit, new
commit, Broker access or system mutation. Ordinary own-process ps succeeded
outside the tool sandbox but failed both under native allow-default Seatbelt and
the candidate profile. Non-setuid libproc returned PID/UID/start/path for our own
synthetic processes inside those profiles. Both confined and unrelated plain
Python processes reached self-created IPv4/IPv6 ephemeral loopback endpoints;
listeners were closed. This establishes the candidate's missing unique-entrypoint
control, not PF filtering or TWS reachability.

Owner authorized five read-only sudo/PF inspections. The first sudo -n command
required a password, so subsequent privileged checks stopped. PF runtime policy
and effective ingress remain UNKNOWN; no rules, users, permissions or services
were changed. Existing candidate is NO as a complete deployment; a dedicated
non-login runner UID, fixed one-shot supervisor and PF UID filtering is the single
proposed replacement design, conditional on actual privileged synthetic validation
and targeted acceptance of the explicit distinct-UID/inspection boundary changes.
See [capability decision](IBKR_MACOS_DEPLOYMENT_CAPABILITY_20261116.md). First real
connection and all funding/execution/live gates remain NO-GO.

## First real Paper connection unblock implementation (2026-11-16)

One independent local worktree/branch, `fix/ibkr-first-readonly-unblock`, based on
`c6f2d987cf2bc74835b5da6e5cceb814f44e7ac1`; GitHub main rechecked at the same SHA.
Preserved the earlier uncommitted readiness report/progress in this delivery and
left the original main worktree untouched. Local HEAD and final file hashes are
recorded externally after commit. No push, PR, merge or real Broker connection.

Implemented a narrow wildcard-listener path requiring accepted localhost evidence
and actual PF enabled/rules/interfaces/state verification, preserving exact
process ownership and fixed 127.0.0.1:7497 destination. Real scopes now accept an
unknown pre-handshake version under fixed 219–226 bounds and bind the actual native
version once to the unchanged approval scope/lease/generation before startApi.
The configuration evidence uses that version; no retry or deadline reset. Added a
fixed-location default-closed Bootstrap with root-controlled image/acceptance
verification, process confinement, pre-install host checks and local revocation.
Socket, SDK, Handshake, Lease, execution modules and uv.lock are unchanged.

Actual final focused tests: **424 passed**, 0 failed/skipped, one existing
threaded-fork warning, 37.11s, under effective OS network denial, scrubbed
environment, Python socket/DNS denial and synthetic/FakeSocket fixtures. Selected
new cases plus affected R1/H1 readback/evidence/lease regressions preserve H1-RB-01,
H1-RG-01 and R1 timing/revocation guards; no M1–M6 re-audit or full-suite claim.
Locked offline sync succeeded from existing cache, with no download/lock change.
The changed opt-in verifier separately passed its 239-case subset in 30.75s.
Repository-wide Ruff check/format (286 files) and git diff --check passed.
No remote CI or independent acceptance for this unpushed candidate is claimed.
Initial failed sync and 73-failed/119-passed serialization regression are retained;
the corrected JSON-list representation passed subsequent complete runs.

Actual OS results: PF candidate syntax/normalized rules verified with dry parsing,
but live /dev/pf inspection is denied and sudo -n requires a password. Native
Seatbelt confinement blocked both bind families, file write/chmod, shell and
Python re-exec; lsof worked, ps failed EPERM. This host's ps and sudo are setuid.
Literal IPv4 Seatbelt syntax was rejected; supported localhost:7497 syntax was
used while the gate retains exact AF_INET destination. No network connect canary
was used. The candidate cannot install authority until host inspection works.
Effective ingress and machine-wide entrypoint/other-client association are NOT
VERIFIED; no root installation, policy load or independent acceptance is claimed.

See [the single acceptance/runbook package](IBKR_FIRST_CONNECT_UNBLOCK.md) for
changed files, trust assumptions, private evidence paths, concrete fixed-location
candidate command, Client ID 101 proposal (not reserved), remaining external
prerequisites and cleanup/STOP. FIRST REAL READ-ONLY CONNECT, Funding Admission,
Paper Execution and Live Trading remain **NO-GO**. No credentials/private account
contents, TWS configuration changes, orders/cancellations or spending occurred.

## First-connection blocker classification follow-up (2026-11-16)

Reviewed only the existing R1 listener/claims/version checks, current native
negotiation hook, SDK feature constants and local lease semantics, alongside IBKR
official documentation. No Broker access, TWS settings change, production patch,
permission installation or tests occurred in this analysis-only follow-up.

The wildcard listener is not evidence of remote accessibility. R1's literal
loopback-bind assumption and its pre-handshake exact server-number requirement
need narrowly reviewed changes for the current first-attempt workflow; source
ownership/loopback destination/ingress restrictions and supported version bounds
must be preserved. Client ID can be reserved and locally checked before connect,
but server-side acceptance can only be observed in the authorized attempt. No
new SDK, Socket, Handshake, Lease or trading implementation is proposed.

The dated readiness report now specifies owner-custodian versus independent
reviewer responsibilities, the minimal fixed-bootstrap/OS installation scope,
automatic-binding claim clarification, and ordered prerequisites. No working
production entrypoint enforcement or independent deployment acceptance is claimed.
The earlier candidate image remains tied to its original source bytes and must
be regenerated after an accepted patch. FIRST REAL READ-ONLY CONNECT, Funding
Admission, Paper Execution and Live Trading remain NO-GO.

## First real Paper TWS connection preparation (2026-11-16)

**FIRST REAL READ-ONLY CONNECT: NO-GO.** Verified local HEAD and GitHub main at
`c6f2d987cf2bc74835b5da6e5cceb814f44e7ac1`; exact post-merge push/main
[CI #127](https://github.com/liltonyli/AlphaForge/actions/runs/44030295027)
completed success at 2026-11-17T06:26:24Z, with both jobs successful. R1-OPS-01's
independent acceptance is inherited from merged PR #69, not reopened. No M1–M6
or R1 re-audit and no production source/lock changes.

Prepared a private candidate in
`/private/tmp/alphaforge-r1-first-connect-prep-20261116`: exact 136-file R1 source
snapshot, pinned SDK 1052.1, copied Python 3.12.16/protobuf 7.36.2 and existing
lock-matching import dependencies, manifests, empty 0700 reserved directories,
and a UDRO image. Actual focused developer verification: 11 offline checks passed
under OS network denial, isolated no-site Python and socket/DNS audit denial
before application imports. Image checksum and all 5501 entries verified, with
no extra/missing paths; read-only mount rejected writes with EROFS and was detached.
Initial sandbox restrictions and missing-pandas packaging failure are preserved
in private history; the corrected dependency closure passed. No full suite or
independent deployment acceptance is claimed.

A subsequent probe-compatibility check under the offline profile rejected ps
with EPERM; the profile is not production-compatible. A separately approved
read-only ps/lsof invocation with Python socket denial supplied the final B
snapshot at 2026-11-17T06:38:00Z. This failure is retained separately from the
11 passing preparation checks. Final Ruff lint, Ruff format (282 Python files)
and Git diff whitespace checks passed; source/tools/tests/lock diffs are empty.

Actual OS metadata identified current TWS PID 96404 / UID 501 and a wildcard
`*:7497` listener. This conflicts with unchanged R1's required exact loopback
listener. Owner supplied class-A UI observations: Paper identity confirmed,
build 10.50.1h, socket clients/Read-Only/localhost-only ON, port 7497, open-order
download/resubmission OFF, negative-number IDs ON, Master ID blank. Automatic
binding remains UNKNOWN; clientId is not reserved/verified. These attestations
are neither native server compatibility nor independently authenticated identity.
No account identifier or private account contents were collected or recorded.

Owner confirms no accepted custodian/Bootstrap/OS procedure exists. The existing
contract permits the owner to act as installation custodian/operator, but requires
independent acceptance of that procedure and its enforceable entrypoint/network
association. Both trust anchors remain None; no production bootstrap/network
permission was installed. Temporary custody is not durable retention. Exact real
command is unavailable pending these concrete blockers and separate operator
approval. Funding Admission, Paper Execution and Live Trading remain NO-GO.

See [the dated readiness report](IBKR_FIRST_REAL_CONNECTION_READINESS_20261116.md)
for candidate hashes, actual TWS evidence classes, minimum personal-project
deployment responsibilities, scoped acceptance handoff, retention and STOP plan.
No TWS connection, Broker configuration write, order, cancellation, retry,
credentials, spending, commit, push, PR or merge occurred.

## R1-OPS-01 legacy production socket deactivation (2026-11-16)

**Local security acceptance: ACCEPT / R1-OPS-01 CLOSED for the supported legacy
production socket boundary.** Independent Astra High audit found no blocking
finding in the reviewed correction. This is neither deployment acceptance nor
permission to connect. Historical OPEN notes below describe earlier milestones.
Funding Admission, Paper Execution and Live Trading remain **NO-GO**.

Base: `fe334071523a0cf2cc68262f4f23b3606a3c9d78` (merged PR #68).
GitHub API reads verified latest `main` equals this exact Base, including a final
recheck. Post-merge push CI [run 44025813024](https://github.com/liltonyli/AlphaForge/actions/runs/44025813024)
completed successfully at 2026-11-17T05:49:10Z (2026-11-16 Pacific); both Tests and
Ruff and Frontend verification jobs succeeded. This is Base CI evidence, not CI
for the unpushed local change. No remote write was performed.

Independent worktree:
`/private/tmp/alphaforge-ibkr-legacy-real-network-deactivation-v1`, branch
`fix/ibkr-legacy-real-network-deactivation-v1`. The original main worktree was
clean and remains untouched. The final local commit and changed-file hashes are
recorded in the local verification manifest and independent audit attestation;
no commit identifier is embedded recursively in its own source.

Inspected all requested modules, their consumers, native SDK connection wiring,
launchers and verification seams. Both handshake launcher / module `main` /
`_run_gate` and scoped launcher / module `main` / `_run_from_preflight` /
`_run_scoped_gate`, shared `_launch_gate`, direct `_Activation` and direct
`PaperReadOnlyWireAdapter._start_with_activation` converge on the legacy
`_Activation.open_socket`. The handshake module's `-m` dispatch calls `main`;
the scoped module has no `__main__` dispatch. The full inventory and operational
impact are in `IBKR_R1_REVIEWED_READONLY_CONNECTION_V1.md`.

Only one production method changed. After existing claim/reuse checks consume
`_opened`, it requires a callable controlled factory and removes the real socket
constructor. Factory=None and non-callable values fail closed with
`legacy_real_activation_disabled`. The config-purpose denial and rejection of
socket instances remain. A failed attempt cannot retry even if its factory is
later replaced. Operator prompts/evidence can still occur, but legacy production
runs end INCOMPLETE before constructor/connect/send and return failure. No retry,
fallback launcher, order/cancel/config-write or execution permission was added.

`_RealActivation` has separate construction/open overrides and was not edited.
Its issuer and accepted deployment remain None. No issuer/bootstrap was installed
or changed. Explicit FakeSocket factories retain offline behavior. Two old
remediation-verifier success/failed-close cases were migrated from a monkeypatched
production constructor to existing `run_scoped_offline`, preserving wire,
evidence-ordering and physical-close assertions; evidence kind now correctly
asserts `controlled_fake_wire`. A new opt-in verifier runs the new native cases.

| Final local check | Actual result |
| --- | --- |
| New legacy adversarial pytest selection | **20 passed**, 0 failed/skipped, 0.29s; opt-in verifier separately **20 passed**, 0.26s |
| Affected IBKR/H1/R1, wire/activation/lease/cleanup, financial/pinned/replay selection | **3,000 passed**, 4 SDK-free deselections, 0 failed/skipped, 5 warnings, 67.33s |
| Four SDK-free boundary tests, fresh isolated process | **4 passed**, 0 failed/skipped, 0.13s |
| Existing native verifiers | Wire **30**, handshake **21**, activation **13**, scoped **19**, remediation **8**, bootstrap **20**; all passed, all exit 0 |
| Locked environment | `uv sync --locked --offline` exit 0; 42 resolved, 41 installed from existing cache, no download/SDK install/lockfile change |
| Complete Ruff lint / format / Git diff checks under OS denial | All exit 0; **281** Python files already formatted |

The final distinct pytest selection is **3,024 passed**, excluding repeat runs;
separate native unittest verifiers total **111 passed**. No full-repository pytest
or local-branch remote CI is claimed. Existing warnings are one threaded-fork
DeprecationWarning and four NumPy generic-timedelta dependency deprecations.
Python 3.12.16, pytest 9.2.0, Ruff 0.17.4, protobuf 7.36.2 and unchanged pinned
SDK 1052.1 were used. The SDK source manifest is validated by existing staging;
no Broker application/process/settings/account observation was made.

Every test process used macOS Seatbelt network denial, empty environment,
isolated Python, fictional data, Python socket/DNS audit denial, and disabled
pytest plugin autoload. Wrappers first verified OS denial of loopback ephemeral
bind, fictional credential-canary read and repository write. No outbound connect
was used as a canary. Commands/profile/logs/selections and SHA-256 inventory are
in `/private/tmp/alphaforge-r1-ops01-verification`; repository data/caches and
verification artifacts were not added to Git.

Initial runs and corrections are retained rather than hidden: nested Seatbelt
installation required authorized escalation; a default uv cache lock was denied
before offline synchronization succeeded. Initial new tests were 19 passed / 1
failed because the direct adapter reports INCOMPLETE rather than propagating the
socket exception; the assertion was corrected to verify terminal failure, empty
wire trace and reuse denial. Initial affected tests were 2 failed / 2,998 passed
because the wrapper omitted the existing ALPHAFORGE_DENIED_CANARY variable;
correcting only that wrapper produced the complete 3,000-pass rerun. The migrated
verifier initially failed its old unverified_wire label assertion; its explicit
controlled transport now requires controlled_fake_wire and all eight cases pass.
An initial Git check exited 0 but xcrun cache writes were denied; invoking the
actual Git binary produced a clean final check. No product bypass was observed.

Independent Astra High audit is retained at
`/private/tmp/alphaforge-r1-ops01-independent-audit/report.txt` (original report
SHA-256 `5b8be7b6a139e361909a9e9f75adff0b522fad305dce7f4e5566ed542feddb78`).
It independently reproduced both prior constructor paths with pure in-memory
sentinels, proved zero post-fix constructors/frames with real SDK gate runners,
verified terminal reuse and 16-thread contention behavior, ran 212 pytest cases
(across an initial 211-pass/one missing-canary failure and corrected single-case
rerun) plus eight remediation-verifier cases. Its acceptance is limited to exact
reviewed bytes and this legacy boundary, not an external operational signoff.
The final commit/hash correspondence is appended separately to the local audit.

Remaining external blockers: authenticated immutable R1 issuer/bootstrap and
accepted deployment; enforceable supervisor/OS entrypoint-network association and
other-client controls; separate operator authorization for one actual connection;
independent Broker identity/read-only facts. Callable test factories and arbitrary
Python are not a security sandbox; effective OS denial remains mandatory for
verification. No real TWS connection, Broker credentials/private account access,
orders/cancellations, configuration writes, funding, spending, push, PR or merge.
The local change is ready for one eventual PR, but no PR is created or authorized
by this milestone.

## R1-AUD-01 HIGH targeted remediation (2026-11-16)

Independent audit rejected `b2679a38ea1f621a0bf348bc20e4d0128c1dcd1c` with
**Security Acceptance FAIL / PR DELIVERY NO-GO**. R1-AUD-01 HIGH remains pending
independent targeted re-audit; developer fixes do not close an independent finding.
Base remains `0c92e3aea520b591f75f0758a39d4dfd800c760f`. Before modification,
verified exact rejected HEAD, parent/Base, clean existing worktree and branch
`fix/ibkr-reviewed-readonly-connection-gate-v1`. No new branch, reset, rebase,
force push, remote write or change to main was performed.

Read the original independent REPORT.md, manifest, scripts and logs in
`/private/tmp/alphaforge-r1-independent-audit`. Preserved and hash-verified all
3,235 regular files in `/private/tmp/alphaforge-r1-aud01-remediation/original/`,
including original failed reproductions and synthetic evidence; recorded 448
special entries as metadata without reading FIFOs. The initial general archive
copy stopped on FIFO fixtures (exit 1), and a premature pre-test invocation exited
65 before its profile existed; neither was a test run. Corrected preservation to
regular-byte copies plus special-file metadata. No original auditor assertion,
script, log or fixture was modified.

On the unchanged rejected HEAD, the original ten auditor cases produced **10
failed**, exit 1, 6.02s (`before.log`). All five target checkpoints were reached
for both expiry and revocation. The forbidden actions were constructor, connect,
hello send, startApi send and config send respectively; config cases retained
complete fake frames [hello,271,308]. Later acquisition failure did not recall
these actions. Expiry cases use actual wall-clock passage, not simulated expiry.

Root cause: `_check_authorization` checked deployment authority before directory
and evidence validation. Its final H1-RG-01 binding check enforced the acquisition
receipt, not deployment validity. Revocation/expiry during slow work therefore
left a stale authorization for the next action. The targeted fix preserves the
issuer, two-phase timing, SDK/native/Socket/H1/evidence architecture and adds:

- A second exact artifact/deployment check after evidence work, followed by the
  existing complete lease/receipt/H1-RG-01 binding check.
- A final no-filesystem check of original installed issuer/deployment identity,
  immutable scope/digests/purpose, consumed receipt, lease association/terminal
  state, deployment UTC expiry and acquisition UTC/monotonic expiry/drift.
- `authorized_io`: full evidence work stays outside the existing deployment lock;
  nonblocking lock acquisition then repeats the final memory/time check and holds
  that lock across one constructor/connect/send. Contention fails terminally,
  without waiting or retry. Local installation/revocation must use the same lock.
- The same failure latch and fixed diagnostics on both check paths. No expiration
  extension, receipt replay, automatic continuation, reconnect or new permission.

The only shared production extension is the six-line base `authorized_io` context
and the two actual connect/send call sites in wire_transport. That location owns
the real syscalls and is required to serialize local revocation with an operation.
The base context invokes the same original authorization hook once and retains
legacy policy; only real R1 takes the deployment lock. This dependency and its
regression scope were identified before modifying shared code. No new transport,
issuer, approval route, evidence store, financial ledger or execution authority.

First post-fix unchanged auditor run: **10 passed**, exit 0, 6.22s. Existing
R1/H1 plus original H1-RG-01 probes: **279 passed**, exit 0, 23.47s. First new
focused selection: **21 passed**, 169 deselected, exit 0, 3.94s. Added nonblocking
contention and independent final-lease monotonic-expiry coverage; the UTC-expiry
case now explicitly isolates acquisition expiry from deployment expiry. Final
product suite contains 23 new cases plus all 169 existing cases, unchanged in
their assertions. Initial Ruff line-length findings in two new test lines were
resolved by formatting. No post-fix product or original counterexample failure
was observed.

| Final selection / check | Actual result |
| --- | --- |
| Original ten HIGH counterexamples, four unchanged independent controls, H1 readback | **115 passed**, 0 failed/skipped, exit 0, 8.90s; all ten invalidation probes show zero unauthorized actions |
| Unchanged `tools/verify_ibkr_config_real_gate.py`, final code/tests | **192 passed**, 0 failed/skipped, exit 0, 24.70s |
| Remaining IBKR/H1/M1–M6, wire/ordering/authorization/lease, financial/pinned/replay and original H1-RG-01 regressions | **2,716 passed**, 4 SDK-free deselections, 0 failed/skipped, 5 warnings, exit 0, 42.79s |
| The four SDK-free boundary cases in a separate fresh process | **4 passed**, 0 failed/skipped, exit 0, 0.14s |
| Final distinct selected tests, excluding preliminary repeats | **3,027 passed**, 0 failed/skipped |
| `uv sync --locked --offline`, existing cache | Exit 0, 42 resolved / 41 installed packages checked; no download or lockfile change |
| Ruff lint, format and Git diff checks | Passed; 279 Python files formatted |

Python 3.12.16, pytest 9.2.0, Ruff 0.17.4, protobuf 7.36.2 and original pinned
SDK 1052.1 were used. macOS Seatbelt runs required authorized escalation to install
the restrictive nested profile. Every custom runner verified effective OS denial
of network bind, fictional credential-canary read and repository write, then
installed Python socket/DNS audit denial. The repository SDK verifier used the
same OS profile. Only fictional OS/TTY/credential/account fixtures and FakeSocket
were used; no real TWS/process/settings/Broker credentials were accessed.

The five retained warnings are one intentional threaded-fork lease-test
deprecation and four existing NumPy generic-timedelta dependency deprecations.
No warning was suppressed and no dependency changed. No full-repository pytest,
remote CI success or actual operational acceptance is claimed.

Race semantics are explicit. Applied local revocation or expiry found during
validation rejects the next action. A cooperating revoker can apply while slow
reads occur; it cannot apply between the locked final decision and that syscall.
A pending revocation request is not misreported as already applied. Expiry after
the last clock sample, in-flight syscalls, partial sends, external undelivered
revocation and privileged changes outside the lock cannot be made cross-process
atomic here. Preserve unknown/partial effects and stop subsequent actions; failed
physical/reader/lease cleanup retains the existing fence. No retry or renewal.

R1-OPS-01 MEDIUM remains **OPEN / external operational blocker**. Unchanged
independent controls confirm the old handshake and snapshot production paths can
use real-capable activation independently of R1 (FakeSocket only in verification).
They retain their own TTY/SDK/preflight gates, cannot use an R1 receipt or config
request, and grant no execution authority. The R1 runbook now specifies technical
bootstrap/entry-point/network restrictions; a filename ban or R1=None alone is
insufficient. If those restrictions cannot be independently established, the
smallest separately reviewed fallback is rejecting legacy factory=None socket
creation, with both legacy launcher/SDK/wire/lease/cleanup regression partitions.
That legacy policy change is not silently included in this HIGH fix.

The six changed files are config_readback_gate.py, wire_transport.py, the direct
real-gate test and the H1/R1/PROGRESS documents. Both real trust anchors remain
None. Software binding validation, authenticated independent bootstrap acceptance,
operator permission for one connection and independent Broker facts remain four
distinct layers. The latter three are not supplied by hashes or synthetic tests.
Post-merge CI evidence and current real prerequisites remain external blockers.
Funding Admission, Paper Execution and Live Trading remain **NO-GO**.

Exact command/environment arrays, exit codes, file/artifact/log hashes and final
local child commit are retained in
`/private/tmp/alphaforge-r1-aud01-remediation/audit-manifest.json`. The rejected
commit and original audit bytes remain preserved. The local correction is ready
for targeted independent Astra High re-audit; no independent closure/acceptance,
push, PR, merge, TWS connection, order/cancellation or spending is asserted.

## R1 minimum reviewed read-only connection patch (2026-11-16)

Local implementation and offline verification only; independent Astra High audit
pending. Funding Admission, Paper Execution and Live Trading remain **NO-GO**.
Neither `_APPROVED_ISSUER` nor `_ACCEPTED_DEPLOYMENT` is installed. No TWS/Broker
connection, private account/settings/credential access, orders, spending, push,
PR or merge occurred.

Base and initial local HEAD: `0c92e3aea520b591f75f0758a39d4dfd800c760f`.
Verified local main/origin/main and GitHub connector main at that exact SHA;
PR #67 is merged to it. The workflow-runs connector repeatedly returned no runs
and combined status returned no statuses. Public API fallback returned 404.
**Post-merge CI success is UNKNOWN, not PASS**; retain this external prerequisite
for independent deployment acceptance. The original main worktree was clean.
Created clean independent branch `fix/ibkr-reviewed-readonly-connection-gate-v1`
in `/private/tmp/alphaforge-ibkr-reviewed-readonly-connection-gate-v1`.
The initial sandbox denied Git metadata writes; authorized escalation created
only that local branch/worktree. History and the original main remain unchanged.

Inspected existing H1/M2 and M1–M6 safety contracts. Production changes are
confined to `ibkr/config_readback_gate.py`; no shared Socket, SDK, Handshake,
Bridge, lease, evidence, journal, financial ledger or order infrastructure changes.
The old arbitrary review-reference record is now insufficient: an independently
installed deployment acceptance must bind the exact issuer, code/dependency
fingerprint, canonical deployment/evidence roots, reviewer, purpose, connection
claims, attempt and bounded validity. Missing, expired, revoked or mismatched
bindings deny. This is a private deployment handoff, not authentication by hash;
the separately reviewed immutable bootstrap remains an external requirement.
Consumption before review and existing exclusive evidence directories prevent
ordinary repeat/replay. No public installer or old-launcher inheritance is added.

The former shared ten-second human/acquisition budget is split into at most
120 seconds for exact review/reattestation, then one at-most-ten-second scope
after fresh identity checks. No Adapter/Bridge or runtime lease exists during
human review. Original claims and initial observation are retained in intent.json;
approval.json binds final reattestation, fresh OS observation, deployment/review
hashes and the new scope/lease/generation. The final H1-RG-01 dual-clock guard stays
last; expiry never gains the 250 ms drift allowance. Read-Only ON, automatic
binding OFF and the newly explicit, separate resubmission OFF claim are required.
Network/request/physical-close/reader/cleanup bounds and H1-RB-01 remain unchanged.

Actual local verification used Python 3.12.16, pytest 9.2.0, Ruff 0.17.4, official
manifest-pinned SDK 1052.1 and protobuf 7.36.2. `uv sync --locked --offline`
succeeded using the existing cache with no download or lockfile change. An initial
empty task cache lacked pyarrow; default cache reuse required the authorized cache
lock write. Nested Seatbelt setup also required escalation; the executed profile
then denied OS network bind, fictional credential-canary read and repository
write, with explicit probes before each custom runner. Real Socket/DNS Python
audit denial was additionally active. Every Broker/TTY/process fixture was
fictional; tests did not observe an actual TWS process.

| Final partition / check | Actual result |
| --- | --- |
| Unchanged `tools/verify_ibkr_config_real_gate.py`, OS-denied, final gate tests | **169 passed**, 0 failed/skipped, 13.74s |
| Direct H1 config readback suite, pinned SDK/FakeSocket | **101 passed**, 0 failed/skipped, 2.43s |
| Remaining IBKR suites, M1–M6, financial/pinned/replay boundaries and unchanged original H1-RG-01 auditor script | **2,716 passed**, 4 deliberately deselected for SDK-free isolation, 0 failed/skipped, 5 warnings, 41.72s |
| Those four SDK-free import/network tests in a fresh no-SDK process | **4 passed**, 0 failed/skipped, 0.13s |
| Total final distinct selected tests | **2,990 passed**, 0 failed/skipped |
| Ruff lint / format | Passed; 279 Python files already formatted |
| Git diff whitespace and scope checks | Passed; five intended files only |

Failure history is retained, not presented as passes: first integration run
87 failed/41 passed because review.json was outside the existing evidence filename
allowlist. Reused intent.json/approval.json without changing that allowlist or
adding a store. Next run had 3 failed/125 passed: two old probes fired at the newly
inserted final-review checkpoint, and rollback diagnostics needed the full final
clock guard order preserved. Corrected probe targeting and guard ordering without
weakening assertions. Expanded run then had 3 failed/257 passed because the new
clock fixture lacked fromisoformat; corrected the fixture. Subsequent focused run
passed 268 tests. The final separate resubmission prerequisite adds two cases.
The first broad SDK run had 4 failed/2,716 passed: four existing SDK-free tests
correctly rejected SDK imports from that runner. Their final separate run passes;
no assertion or production boundary was relaxed. The first direct verifier run
could not read its original denied working directory; rerunning from the dedicated
worktree succeeded. All raw logs remain outside Git.

Five final warnings are disclosed: one existing threaded-fork deprecation from
the intentional inherited-lease test and four NumPy generic-timedelta dependency
deprecations. They were not suppressed. No full-repository pytest pass or remote
CI success is claimed; the complete selected paths and exact commands are in the
external verification manifest.

Changed files are the gate, its direct test, `docs/IBKR_H1_CONFIG_READBACK_V1.md`,
`docs/IBKR_R1_REVIEWED_READONLY_CONNECTION_V1.md` and this progress file. The R1
contract documents the precise independently accepted installation action,
A/B/C/D evidence distinctions, external checklist and minimal first-attempt
runbook. Current real account/session/process/settings/compatibility facts,
reviewer/bootstrap acceptance, post-merge CI evidence and explicit single-real-
connection authorization remain UNKNOWN/BLOCKED. The local artifact is ready for
independent Astra High review, not operational acceptance or activation.

Evidence: `/private/tmp/alphaforge-r1-verification/` contains the deny profile,
runner, full selections, original unchanged auditor copy, all logs and an
`audit-manifest.json` with exact final local commit, artifact/file/log hashes,
versions and commands. The local child commit is recorded there after creation;
no push/PR/merge is authorized or performed.

## Module 6 M6-AUD-01 HIGH remediation (2026-11-16)

Independent audit of `5ea2618506bb5d72e936c6b4d719b270f9a8df44` returned
**Security Acceptance: FAIL / PR DELIVERY: NO-GO**, with HIGH M6-AUD-01.
The original finding and failed candidate are preserved. Before modification,
verified that exact clean HEAD, its parent/base
`592ad985e05994b2ef5647658755659937fd7c1b`, ancestry, the existing Module 6 branch
and worktree. No rebase, reset, remote write or new worktree was performed.

Read the original independent manifest, final/initial adversarial logs, retained
SQLite journals, `test_adversarial_m6.py`, `reproduce.sh`, runner and OS profile in
`/private/tmp/alphaforge-m6-independent-audit`. No standalone AUDIT_REPORT.md is
present there; the manifest contains the explicit HIGH finding and FAIL verdict.
The auditor's original assertions and artifact bytes are unchanged. Retained
original artifact hashes and complete raw SQL table dumps of all three synthetic
counterexample journals in `/private/tmp/alphaforge-m6-aud01-remediation`.

Ran the original `reproduce.sh` before code modification: **3 failed, 6 passed**,
exit 1, 0.36s. Duplicate PREPARED with fabricated killed=True, fabricated epoch=42,
and unchanged duplicate declaration each incorrectly yielded positive JOURNAL and
OWNER findings; the killed variant additionally claimed committed Kill Switch ON.
Public JSON and failure traces are preserved in `original-before.log`.

The correction moves legality checks to shared durable replay, before incomplete
marker state can establish a checkpoint. Extracted existing HTTP-v2 framing and
storeless exact-prefix replay into `paper/execution_trace.py`, retaining v2's
separate admission grammar while adding the actual single-declaration grammar for
legacy fake, coordination-v1, HTTP-v1 and M4. No financial state machine or new
order ledger is introduced. M6 reads only the semantically verified persisted
snapshot for Stop/epoch findings. Readable rejected history remains INVALID with
a conservative POTENTIALLY_SENT risk classification, not a recovered Broker fact;
original liabilities are preserved on disk and invalid amounts are not certified.

First post-correction run of the unchanged original script: **9 passed**, exit 0,
0.35s (`original-after-initial.log`). Expanded compatibility run: **954 passed,
1 failed**, 2 dependency warnings, 70.11s (`compatibility.log`). The failure exposed
an existing legal idempotent-prepare acceptance barrier with an empty clock trace.
Restored that profile-specific allowance; actual canonical execution must still
reach the barrier and consume exactly its recorded trace. The original assertion
was not changed. Subsequent focused verification: **65 passed**, zero skips,
5.84s (64 new adversarial/compatibility items plus the unchanged failed regression).
Final affected verification is complete; no independent re-audit acceptance is
asserted. OS network, credential-canary and repository-write denial probes passed
before every test run. Funding Admission, Paper Execution and Live Trading remain
**NO-GO**.

| Final selection/check | Actual result |
| --- | --- |
| Canonical durable/coordination/HTTP/pinned replay, owner, inventory, recovery GET, runtime lease, and 73 new integrity cases | **1,391 passed**, zero failed/skipped, 3 warnings, 122.30s |
| M4 supervised lifecycle, M5 native persistence/reconciliation/report/capture/execution, and unchanged M6 A–N suite | **650 passed**, zero failed/skipped, 23.40s |
| Unchanged original auditor script on final code | **9 passed**, zero failed/skipped, 0.34s |
| Final selected tests, excluding focused repeats and diagnostic runs | **2,050 passed**, zero failed/skipped |
| Original three counterexamples, separate public JSON capture | **3 passed**, 0.25s; JOURNAL/OWNER/FENCE all INVALID |
| Separate dependency/fork warning investigation | **2 passed**, 1 warning, 0.02s |
| Ruff `check --no-cache .` | Exit 0, All checks passed |
| Ruff `format --check --no-cache .` | Exit 0, 278 files already formatted |
| `git diff --check` | Exit 0 |

All 51 original M6 tests, including the A–N crash matrix, passed unchanged in the
650-item partition. The original audit's third case is an unchanged duplicate
declaration (`duplicate_only`), not a fabricated third state field; new tests also
cover invalid revision and owner-fenced state transitions. The three original
fixtures retain POTENTIALLY_SENT without a positive integrity, owner or Stop claim.
Their original and final full JSON and raw SQL snapshots are retained externally.

The canonical warnings comprise two NumPy generic-timedelta deprecations from
installed `exchange_calendars/utils/pandas_utils.py:60` and one Python threaded
`os.fork()` warning from the intentional inherited-lease rejection test. A separate
minimal `days_at_time()` probe reproduced the dependency warning with ordinary
inputs; the fork test passed separately. No warning was suppressed and no dependency
or lockfile changed. These warnings remain recorded environmental limitations.

Evidence is in `/private/tmp/alphaforge-m6-aud01-remediation`: `canonical-final.log`,
`native-final.log`, `original-before.log`, `original-after-final.log`,
`original-after-json.log`, `counterexamples-before-after.json`, original/final SQL
dumps, `warnings.log`, and the preserved initial compatibility failure. The final
external `audit-manifest.json` records exact revisions, all selected test paths,
reproduction commands, file/log hashes, runtime versions and the OS profile/runner.
The original auditor artifact hashes are rechecked before handoff.

Changes are confined to four production files (shared trace helper, durable replay,
HTTP-v2 extraction and M6 assessment), one new test file and three contract/progress
documents. A local child commit preserves the rejected HEAD. No push, PR, merge,
Broker/account access, financial booking or spending occurred. This is developer
remediation evidence ready for independent Astra High targeted re-audit; HIGH
closure and Security Acceptance PASS require that independent review. Coherent
rollback/clones, global fencing, remote exactly-once and full account history remain
outside the local proof. Prefix reconstruction has no new performance guarantee.

## Module 6 offline crash recovery assessment (2026-11-16)

Preconditions verified through GitHub: main exactly
`592ad985e05994b2ef5647658755659937fd7c1b`, PR #66 merged to that commit,
post-merge push CI [43975832879](https://github.com/liltonyli/AlphaForge/actions/runs/43975832879)
successful, including Tests and Ruff job `133679423717`. Created clean independent
branch `feature/ibkr-crash-recovery-reconciliation-v1` in
`/private/tmp/alphaforge-ibkr-crash-recovery-reconciliation-v1` at that exact base.
The initial Git metadata write was sandbox-denied; explicitly escalated local
worktree creation succeeded. No GitHub write occurred.

Inspected the requested canonical storage, pinned acquisition, durable execution,
Stop arbitration, reconciliation, recovery GET, owner session, native persistence,
Module 5, supervised lifecycle and runtime lease implementations and their design
contracts. The integration reuses their replay, lease, hash/checkpoint, native
capture and financial projections. It introduces no ledger, decoder, order state
machine, transport, issuer, financial policy or reservation-release authority.

The assessment reads both journals under their existing local leases and verifies
original sources on every public read. It makes no application journal writes and
never invokes restart/rearm. A missing durable Stop is explicitly BLOCKED rather
than presenting assessment-only fencing as an observed Kill Switch. Existing M4
explicit recovery remains a separate recovery-only operation with canonical
restart semantics. Coherent rollback/clones with matching supplied expectations,
external clients and complete remote outcomes remain outside local proof.

Initial focused verification under macOS Seatbelt confirmed OS denial of network
bind, fictional credential read and repository write. First run: 35 passed,
2 failed (new G fixture used timeout, which has no BROKER barrier; new H expected
OFF although canonical timeout handling committed Kill Switch ON). Corrected the
fixtures to exercise a persisted malformed response and simulated filled response
at the intended barriers. Second run: 36 passed, 1 failed because the new H fixture
omitted its fictional BROKER constant import. These failures are retained in
`/private/tmp/alphaforge-m6-verification/focused.log` and `focused2.log`.
After those fixture corrections, the 37-item focused run passed. Expanded
verification then passed as recorded below; no independent audit acceptance is
claimed.

Environment: `uv sync --locked --offline` succeeded using the existing cache in
an isolated worktree venv (Python 3.12.16, pytest 9.2.0, Ruff 0.17.4). Initial uv
cache lock access and nested Seatbelt initialization were denied; authorized
outer invocations succeeded while keeping the explicit OS denial profile.
Dependencies and uv.lock remain unchanged. Funding Admission, Paper Execution
and Live Trading remain **NO-GO**.

### Module 6 final local verification and handoff

| Actual selection/check | Result |
| --- | --- |
| Expanded M6 plus pinned M4/native/M5 integration partition | **649 passed**, zero failed/skipped, 22.36s |
| Added full SupervisedSimulation outer-validator to native-journal assessment | **1 passed**, zero failed/skipped, 0.40s |
| Canonical durable execution, pinned execution, runtime lease partition | **182 passed**, zero failed/skipped, 3 warnings, 9.94s |
| Final selected test items, excluding the earlier focused repeats | **832 passed** (51 M6, 781 existing); zero failed/skipped |
| Ruff `check --no-cache .` | Exit 0, All checks passed |
| Ruff `format --check --no-cache .` | Exit 0, 276 files already formatted |
| `git diff --check` | Exit 0 |
| OS denial probes before imports in each test process | Network bind, fictional credential read, repository write each denied |

The 3 canonical warnings are two existing NumPy timedelta deprecations from
exchange_calendars and one Python multithreaded-fork deprecation in the runtime
lease test. They are not failures and are retained in `canonical.log`.
No unrelated complete suite was run. No existing test assertions were changed.

All three final selections ran using this explicit isolation invocation:

```text
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m6-verification/deny.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin \
  TMPDIR=/private/tmp/alphaforge-m6-verification PYTHONDONTWRITEBYTECODE=1 \
  .venv/bin/python -I -B /private/tmp/alphaforge-m6-verification/run.py <selection>
```

The integration selection used `--sdk` with the original SDK 1052.1 manifest
validation/staging, protobuf 7.36.2 and fictional FakeSocket fixtures:

```text
tests/test_ibkr_crash_recovery.py
tests/test_ibkr_supervised_lifecycle.py
tests/test_ibkr_supervised_lifecycle_remediation.py
tests/test_ibkr_supervised_lifecycle_high_boundary.py
tests/test_ibkr_native_persistence.py
tests/test_ibkr_native_reconciliation.py
tests/test_ibkr_native_report_contract.py
tests/test_ibkr_native_capture_contract.py
tests/test_ibkr_native_execution.py
```

The one added final case used `--sdk` and
`tests/test_ibkr_crash_recovery.py::test_full_supervised_simulation_to_native_assessment`.
The SDK-free canonical selection was `tests/test_durable_execution.py`,
`tests/test_pinned_execution.py`, `tests/test_ibkr_runtime_lease.py`.
Each used its own `--basetemp` directory under the external verification root.
Logs: `integration.log`, `full_binding.log`, `canonical.log`; failed initial
attempts remain in `focused.log`/`focused2.log`, corrected initial run in
`focused3.log`. The external audit manifest pins the final local HEAD, changed-file
hashes, runner/profile and logs. It is a reproducibility aid, not signed evidence.

Changed-file scope is exactly five files:

- `src/alphaforge/ibkr/crash_recovery.py` (new assessment API).
- `tests/test_ibkr_crash_recovery.py` (51 synthetic items, including full M4 binding).
- `docs/IBKR_CRASH_RECOVERY_RECONCILIATION_V1.md` (architecture, A–N matrix, owner/replay limits and audit handoff).
- `docs/IBKR_REAL_PAPER_READONLY_GAP_MATRIX.md` (separate real connection blockers).
- `docs/PROGRESS.md` (actual evidence and limitations).

Local assessment and explicit M4 restart are intentionally distinct: assessment
cannot claim a durable Stop when only volatile fencing existed. Native status is
still identity-only, fees are never final, matching inputs do not authenticate a
Broker, and coherent rollback with matching local pins cannot be disproved.
The M4 profile is not added to pinned writable acquisition. No global fencing,
remote exactly-once, real financial restoration or reservation release is promised.
The real Paper read-only matrix requires a separately accepted operational
contract, trusted issuer/operator authorization and fresh actual TWS/account/
settings/compatibility/cleanup evidence before any controlled real connection.

Ready for **independent Astra High audit**, not independently audited or accepted.
Stop at local commit/verification: no push, PR, merge, real issuer, Broker connection,
orders, paid service or spending. Funding Admission, Paper Execution and Live
Trading remain **NO-GO**.

## Module 5 M5-RA-01 capture correspondence remediation (2026-11-16)

Read the complete independent re-audit and its unchanged fixtures. It closed
M5-AUD-01 but rejected remediation HEAD
`e0866a630884b817d2844f6d36bd356effedc50b` for MEDIUM M5-RA-01: cached events and
snapshot could agree while their attached captures did not support them.
Before edits verified clean branch `feature/ibkr-native-fill-fee-reconciliation-v1`
in `/private/tmp/alphaforge-ibkr-native-fill-fee-reconciliation-v1`, that exact HEAD,
its parent `377f978d793fe0d2aa8acde8e17affeaeeda9b48`, and exact merge-base
`e9d5ab60416d2422ce4711971e30db57dd5831c8`. All prior commits are preserved.

Before production changes, all six original counterexamples failed as reported:
no executions, missing fee, conflicting fee, corrupt capture bytes, capture
problem, and wrong generation. Aggregate remained INDETERMINATE but EVIDENCE,
FILLS and COMMISSIONS exposed unsupported CONSISTENT_UNVERIFIED findings in JSON.
Their unchanged assertions now all pass with every dimension INVALID,
report_valid=false, findings=[], and no financial/execution authority.

Minimal production change is confined to native_reconciliation.py. The shared
report boundary reuses replay_native_captures with the complete attached evidence
and original limits/pinned wrapper context, then compares the entire derived
Observation without replacing anything. A typed structural comparator preserves
float/Decimal representations and legitimate NaN quarantine diagnostics. It adds
no decoder, ledger, order state machine, source authentication or validity cache.
Every public read revalidates, including after direct construction, replacement
or object.__setattr__ mutation. Existing reconciliation arithmetic and all shared
native, journal, M1-M4, Contract A/B, Risk, Kill Switch, idempotency and reservation
code remain unchanged. Dependencies and uv.lock are unchanged.

Changed files: src/alphaforge/ibkr/native_reconciliation.py;
new tests/test_ibkr_native_capture_contract.py;
docs/IBKR_NATIVE_FILL_FEE_RECONCILIATION_V1.md; docs/PROGRESS.md.
No existing test file or independent fixture was edited.

Actual verification: Python 3.12.16, pytest 9.2.0, existing manifest-verified SDK
1052.1, protobuf 7.36.2, Ruff 0.17.4. All data is explicitly fictional.

| Selection/check | Actual result |
| --- | --- |
| Six original M5-RA-01 cases before edits, SDK-free | **6 failed**, 58 deselected, 0.17s; exit 1 |
| Same six after correction, SDK-free | **6 passed**, 58 deselected, 0.23s; exit 0 |
| Original four M5-AUD-01 assertions after correction | **4 passed**, 68 deselected, 0.11s; exit 0 |
| Final pinned SDK targeted/affected partition | **758 passed**, zero skips, 9.75s; exit 0 |
| Final SDK-free observations/Bridge partition | **362 passed**, zero skips, 0.24s; exit 0 |
| Combined final test items (standalone repeats excluded) | **1,120 passed**; no unrelated full suite |
| Deliberate SDK-preload collision reproduction | **2 failed**, 0.09s; exit 1, separately classified |
| Restricted Ruff tree lint | Exit 0, **six denied-traversal warnings**; not complete coverage |
| Restricted Ruff tree format | **Exit 101**, panic `Expected a ruff source file`; not a pass |
| Complete explicit 226-file Git Python manifest lint | Exit 0, no warnings |
| Same manifest format check | Exit 0, **226 files already formatted** |
| git diff --check | Exit 0 |
| OS probes before project imports | localhost bind, fictional credential read, repository write each denied with PermissionError |

The 758 partition consists of 75 new capture-contract items, 67 prior report-contract
items, 65 unchanged original Module 5 items (including all six pinned Classic/
Protobuf scenarios), all 72 first-audit items, all 64 re-audit items and 415 native
execution/persistence/bootstrap/reconciliation items. The original four also occur
in the prior report-contract file; reported totals count test items, not unique
assertions. Legitimate full/partial fills, zero/missing/delayed/orphan fees, exact
execId deduplication, conflicts, journal reopen/crash behavior and false authority
flags pass. New tests cover changed captures/events/snapshots, absent/corrupt/
duplicate/conflicting captures, source identity/generation, evidence loss,
restart with mismatched input, custom limits and missing/wrong Protobuf context.

Intermediate failures are retained, not omitted: the first 683-item run had
**682 passed / 1 failed** because ordinary dataclass equality rejects independently
replayed NaN in an otherwise legitimate quarantined commission. The typed bounded
comparison fixed that compatibility issue without changing the fixture. The next
758-item run had **757 passed / 1 failed** in a newly written Protobuf adversarial
test: its supposed swapped events were actually identical to the original. The
fixture now supplies a different partial execution and explicitly asserts event
inequality; its INVALID assertion was not relaxed. Final results are above.

Environment dispositions are independent of M5-RA-01. The two SDK-free tests
explicitly assert ibapi is absent; intentionally preloading pinned SDK causes
those assertions to fail. Both pass in the clean 362-item SDK-free partition.
The six product counterexamples reproduce before and pass after without any SDK
staging. No production change disguises the import collision.

Exact Ruff invocations, from the feature worktree, under the saved OS profile:
`.venv/bin/ruff check --no-cache .` => 0 with six warnings;
`.venv/bin/ruff format --check --no-cache .` => 101.
The read-only alternate supplies every sorted unique path from
`git ls-files -co --exclude-standard '*.py'` as explicit arguments to
`.venv/bin/ruff check --no-cache <226 paths>` and
`.venv/bin/ruff format --check --no-cache <226 paths>` => 0/0. Its profile additionally
allows reading dashboard/scripts/check_offline.py. No source exclusions, SDK or
Ruff upgrade, production workaround or false claim that the crashing command passed.

External reproducibility artifacts (not in Git):
`/private/tmp/alphaforge-m5-ra01-remediation/` contains commands.json, scrubbed
SDK/portable runners, deny.sb/tooling.sb, original-hashes.json, before/after six-case
JSON diagnostics, every test log (including failed intermediate runs and SDK
collision), full Python manifest and Ruff exact-command/subprocess-exit summaries.
The independent fixtures retain their original source and assertions. An external
autouse plugin redirects only their six hard-coded diagnostic JSON writes into
this new artifact directory; the original audit directory is OS read-only. All
26 original top-level audit files were hash-checked unchanged after verification.
SHA-256 of test_targeted_m5.py:
`5f72be19e99728ab413537343356ba6fa030edc6ccf9ee46447f972cb4d9e996`;
test_independent_m5.py:
`69072f8b8e637da9ce410306a56bb0a5e7fa6adfe07c67c2a2e93b7555059cd5`.

Ready for independent Astra High re-audit, **not independently accepted**. This is
bounded consistency of supplied evidence, not Broker authentication, historical
completeness, settlement, final fees, financial booking, reservation release or
permission. Coherently fabricated evidence or omissions from all supplied inputs
remain outside this boundary. No performance claim. No push, PR, merge, rebase,
Broker connection, account access, order or spend. Funding Admission **NO-GO**;
Paper Execution **NO-GO**; Live Trading **NO-GO**.

## Module 5 M5-AUD-01 targeted report-contract remediation (2026-11-16)

The independent audit rejected `377f978d793fe0d2aa8acde8e17affeaeeda9b48` for
MEDIUM M5-AUD-01: direct reports could publish unsupported positive dimension
outcomes. The rejected commit and historical audit verdict are preserved.
Verified before edits: clean `feature/ibkr-native-fill-fee-reconciliation-v1`
worktree `/private/tmp/alphaforge-ibkr-native-fill-fee-reconciliation-v1`, exact
HEAD above, direct parent and merge-base
`e9d5ab60416d2422ce4711971e30db57dd5831c8`. No rebase, remote mutation or rewrite.

Read the original audit report and all four original counterexamples in
`/private/tmp/alphaforge-m5-independent-audit/test_independent_m5.py`.
Before production edits, reran those unchanged assertions under OS denial:
**4 failed, 68 deselected**, 0.12s. Two cases incorrectly accepted Code.FULL for
IDENTITY/COMMISSIONS. Two incorrectly accepted COMMISSIONS/CHECKED with zero
associations, missing_fees=None or 1, observed_fee_total=None and no native view.
The public dimension was CONSISTENT_UNVERIFIED while aggregate was INDETERMINATE.

The correction adds one bounded report-invariant boundary shared by construction,
dimension access, aggregate access and JSON serialization. It validates the closed
finding grammar, duplicate/contradictory completion findings, bounded exact numeric
fields and native event/snapshot agreement using the existing reducer/source bounds.
Positive dimensions require actual evidence, the right completion code and numeric
support. FULL requires a private original_quantity copied from the registered
PreparedOrder, exact observed quantity and zero arithmetic unobserved quantity.
Successful commission association requires supported native execution/fee evidence,
exact counts, no missing/orphan fees and a present matching observed subtotal.
Unknown history, fee finality, inventory and permissions remain unknown/false.

Malformed public grammar retains fixed invalid_data exceptions. Contradictory
semantic content stays private for inspection, while every dimension and aggregate
are INVALID; JSON exports report_valid=false and findings=[] rather than the
contradictory positive findings. It never invents supporting findings. Valid normal
reports have report_valid=true, which is internal agreement only, never trust or
permission. Construction is checked; replacements and reads revalidate without a
cached validity result. Empty/partial reports never gain missing successful checks.

A necessary diagnostic propagation at the existing evaluator's suppression point
also marks dependent FILLS/COMMISSIONS completion findings BLOCKED when their
numeric support has been suppressed. This prevents normal conflict reports from
retaining unsupported success labels; all reconciliation arithmetic, native
execId deduplication, corrections, persistence and reservation behavior is unchanged.
No decoder, ledger, state machine, transport, issuer or financial contract added.

Only four files change: `src/alphaforge/ibkr/native_reconciliation.py`, new
`tests/test_ibkr_native_report_contract.py`, the existing Module 5 contract document
and this record. The original 65 Module 5 tests and every existing native/M1-M4/
financial test are unchanged, as are shared production code, SDK, Risk, Kill Switch,
Contract A/B, BUY/SELL separation, recovery fences, dependencies and uv.lock.

Actual verification (fictional evidence, Python 3.12.16 / pytest 9.2.0 / pinned
SDK 1052.1 and protobuf 7.36.2):

| Selection/check | Actual result |
| --- | --- |
| Original four safety assertions before modification | **4 failed**, 68 deselected, 0.12s |
| Original four unchanged assertions after remediation | **4 passed**, 68 deselected, 0.11s; also all pass in final original 72-case selection |
| Initial normal Module 5 + original independent audit selection | **137 passed**, 3.47s |
| Final SDK-enabled targeted/affected selection | **619 passed**, zero skips, 7.55s |
| Final SDK-free observation/Bridge files | **362 passed**, zero skips, 0.24s |
| Final combined selection | **981 test items passed**; no unrelated full suite |
| Ruff 0.17.4 lint over complete 225-file Git Python manifest | **PASS**, exit 0, no warnings |
| Ruff format check over same manifest | **PASS**, exit 0, 225 files already formatted |
| Diff whitespace check | **PASS** |
| OS probes before project imports | Network bind, fictional credential read and repository write each rejected with PermissionError |

The 619 partition comprises 67 report-contract test items (including unchanged
copies of the four original assertions), 65 unchanged Module 5 cases, all 72
unchanged external audit cases, and 415 directly affected native execution,
persistence, bootstrap and Paper reconciliation regressions. The six pinned
SDK/FakeSocket Module 5 cases actually ran; no skips are counted as passes.
Normal reports cover full/partial/multiple fills, supported zero, missing/orphan/
conflicting/corrected fees, unknown history and incomplete BUY/SELL evidence.
Public JSON, bounds, replacement/mutation and aggregate/dimension consistency are
explicitly tested. The original independent file is not replaced by the copies;
both run. Their four copied function/decorator ASTs match the originals exactly.

An intermediate new-test run reported **196 passed / 1 failed**. The new privacy
test searched for substring original_quantity, which also occurs in the legitimate
fixed code original_quantity_observed. It now checks absence of the actual private
JSON key and retains the identifier/path/content assertions. No product behavior
changed to hide that test issue; `contracts.log` preserves it. The next selection
passed 618 + 362. One final exact-clientId-type guard and float-clientId case
produced the final 619 + 362 above.

Separate environment/tool dispositions:

| Issue | Classification | Reproduction and resolution |
| --- | --- | --- |
| Two no-SDK-import assertions with SDK preloaded | **B: test environment isolation conflict** | Same two assertions fail under run.py, 2 failures/0.09s. Full two files pass under run_portable.py without SDK staging. Product and assertions unchanged. |
| Ruff restricted whole-tree format traversal | **C: tool execution failure**, triggered by denied directory traversal | Exact `ruff format --check --no-cache .` panics, exit 101, Expected a ruff source file. Corresponding lint exits 0 but has six denied-traversal warnings, so that run is not claimed as clean coverage. |
| Complete explicit Ruff manifest initially blocked on dashboard Python file | **B: OS read allowlist omission** | Explicit lint exits 1/E902 for dashboard/scripts/check_offline.py. Tooling-only profile adds read permission for that one tracked source file. Complete explicit lint/format then both exit 0 without warnings. |

Ruff source selection is `git ls-files -co --exclude-standard '*.py'`, sorted and
deduplicated into python-files.json. The tooling profile retains network/credential
and unnecessary-write denial; it only adds the dashboard source read above. No
Ruff/dependency upgrade, product workaround or broader credential/write permission.
Both original and remediation fictional credential canaries are explicitly denied.
Original audit directory is read-only to the remediation sandbox.

Artifact root: `/private/tmp/alphaforge-m5-aud01-remediation` (outside Git).
Preserved logs: `original-before.log`, `original-after.log`, `initial-after.log`,
`contracts.log`, `regression-final.log`, `portable-final.log`,
`regression-verified.log`, `portable-verified.log`, `sdk-conflict-repro.log`,
`ruff-before-{lint-tree,format-tree,format-explicit}.log`,
`ruff-explicit-denied-dashboard.log`, `ruff-final-{lint,format}.log`.
Complete four before/after public JSON documents are in `public-before.json` and
`public-after.json`; the original minimum missing-fee example now has all dimension
outcomes INVALID, aggregate INVALID, report_valid=false, findings=[], and all
authority flags false. Original JSON and failed assertions are not overwritten.

Reproduction from the feature worktree:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m5-aud01-remediation/deny.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  TMPDIR=/private/tmp/alphaforge-m5-aud01-remediation/tmp \
  .venv/bin/python -I -B /private/tmp/alphaforge-m5-aud01-remediation/run.py current \
  tests/test_ibkr_native_report_contract.py tests/test_ibkr_native_reconciliation.py \
  /private/tmp/alphaforge-m5-independent-audit/test_independent_m5.py \
  tests/test_ibkr_native_execution.py tests/test_ibkr_native_persistence.py \
  tests/test_ibkr_bootstrap.py tests/test_reconciliation.py \
  --basetemp=/private/tmp/alphaforge-m5-aud01-remediation/tmp/regression-verified
```

For the SDK-free 362 cases, use run_portable.py with test_ibkr_observations.py and
test_ibkr_callback_bridge.py and a separate temporary directory. For the four
unchanged counterexamples, select the original external test file with
`-k 'wrong_positive or direct_report' -s`. For Ruff, run the retained
`ruff_explicit.py`; it records exact argv/environment/exit codes and uses
`tooling.sb`. The original rejected revision can be checked out separately without
rewriting this branch; no audit artifact or assertion needs editing.

All original retained audit artifact SHA-256 values remain unchanged; full manifest
is `original-sha256.json`. In particular:

```text
test_independent_m5.py  69072f8b8e637da9ce410306a56bb0a5e7fa6adfe07c67c2a2e93b7555059cd5
AUDIT_REPORT.md         726a820ec890824d8f138fc2185452b8ef05466dadd329d6a88eb1ce402f6183
report-repro.log        46c0e9a89a065d3b382749e5d6f7de3db22b3cf1df7bce339042f277fe8625eb
```

Local remediation is ready for independent Astra High targeted re-audit; it is
not independent acceptance. Coherently forged local evidence is not authenticated
by report invariants; raw-source verification still belongs to Bridge/journal.
Real identity, history completeness, fee finality/upper bounds, verified ownership,
settlement/reservation release and real recovery remain unresolved. All financial
and execution authority fields stay false. No Broker/TWS connection, credentials,
orders, booking, settlement, release, SELL authorization, paid service, push, PR,
merge, rebase or force-push. **Funding Admission: NO-GO. Paper Execution: NO-GO.
Live Trading: NO-GO.**

## Module 5 native fill and fee reconciliation V1 (2026-11-16)

Implemented an offline, observation-only reconciliation projection on independent
branch `feature/ibkr-native-fill-fee-reconciliation-v1`, worktree
`/private/tmp/alphaforge-ibkr-native-fill-fee-reconciliation-v1`.
Exact Base: `e9d5ab60416d2422ce4711971e30db57dd5831c8`.
Before creating the worktree or implementing code, GitHub's main branch API
confirmed that exact latest SHA, PR #65 was confirmed merged to it, and post-merge
push [CI #119](https://github.com/liltonyli/AlphaForge/actions/runs/43825187765)
was completed/success. Original main was clean. No conflicting local changes.

The module reopens the existing NativeEvidenceJournal with its original
registration and reuses native capture replay, canonical identity/execId
semantics, provenance/coverage/expiry checks and immutable reservation claims.
It adds precise Decimal quantity totals, partial/full observed quantity,
cumulative interval overlap/gap diagnostics, exact commission association and
observed fee subtotals. Missing commission remains None; supported explicit zero
remains distinguishable. Fees are not exact booked amounts, fee finality or an
all-fill upper bound. Contradictions and unsupported revisions suppress usable
quantity/fee totals while preserving original source evidence.

Original PreparedOrder/key, session, native identity and journal schema remain
unchanged. No native status-to-fill conversion, second decoder/state machine,
financial ledger, transport, issuer, booking or release is added. Native status
quantities remain unsupported under the existing identity-only contract. New
immutable/versioned reports expose fixed enum diagnostics only in public JSON.
Missing findings remain indeterminate, all positive authority flags remain false,
and reports cannot be used as OneTimePermit. Optional SELL claims reuse existing
PositionOwnership and LocalReservations contracts; BUY fills never become owned
or spendable shares. Fresh independent SELL consent and a separately accepted
inventory/funding/fee/recovery contract remain mandatory external gaps.

Changed files are the new production module, one new test file, the reconciliation
contract document and this progress record. All pre-existing production code,
financial/execution contracts, M1-M4, Risk, Kill Switch, storage schema and uv.lock
are unchanged. The contract document includes the Remaining Native Settlement /
Reservation Release Gap Matrix. No new SDK verifier was necessary: reuse the
existing pinned SDK stage, FakeSocket and lifecycle verifier fixture runner.

Actual verification on the final production/test source:

| Check | Result |
| --- | --- |
| `uv sync --locked --offline` in the independent worktree | PASS; Python 3.12.16, 42 packages resolved, 41 installed; uv.lock unchanged |
| Final SDK-enabled focused/affected partition | **2,111 passed**, zero skips, 32.71s, six existing exchange_calendars/NumPy deprecation warnings |
| Final SDK-free observation/Bridge partition | **362 passed**, zero skips, 0.20s |
| Combined unique final selection | **2,473 passed**, including **65 new Module 5 tests** and **2,408 existing regressions** |
| Ruff lint / format | PASS; 270 Python files formatted |
| Diff whitespace check | PASS |
| OS isolation probes before imports | Network bind, fictional credential-canary read and repository write each raised PermissionError |

The initial 49-case and expanded 62-case new-module runs both passed. The first
combined regression attempt reported **2,471 passed / 2 failed**, six warnings,
33.00s. The failures were the existing tests
`test_determinism_does_not_inherit_decimal_context_or_use_sockets` and
`test_no_socket_sdk_import_transmission_or_permission_elevation`: their explicit
no-ibapi-import assertions conflicted with the SDK-preloading runner. No assertion
was weakened or skipped. The final partitions use an otherwise identical runner
without SDK loading for the complete two affected files, and the original SDK
runner for the other 18 files. Both pass; the original failure log is retained.
The final three new cases assert conflicting totals are unavailable.

The 65 new tests cover exact native identity and request/generation failures,
identical cross-reqId and post-restart duplicates, repeated receipt import,
Decimal partial quantities and out-of-order evidence, overfills/cumulative
overlap/gaps, early/late/orphan/missing/zero/conflicting/corrected fees, currency
and contract failures, status-only completion, source loss/tampering/truncation,
immutable registration/key/session, missing/stale history, interrupted append,
real subprocess death before/during/after SQLite commit, unchanged unknown send
claims, retained BUY/SELL reservations, premature-release registration changes,
external activity/other reservations/insufficient ownership and rejected permit
conversion. Six cases traverse official SDK 1052.1 Classic or Protobuf decoder,
fragmented FakeSocket ingress, capture, journal import/reopen and reconciliation.

Reproduction from this feature worktree (local harness/artifacts remain outside Git):

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m5-verification/deny.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  TMPDIR=/private/tmp/alphaforge-m5-verification/tmp \
  .venv/bin/python -I -B /private/tmp/alphaforge-m5-verification/run.py current \
  tests/test_ibkr_native_reconciliation.py \
  tests/test_ibkr_native_execution.py tests/test_ibkr_native_persistence.py \
  tests/test_ibkr_bootstrap.py tests/test_ibkr_supervised_lifecycle.py \
  tests/test_ibkr_supervised_lifecycle_remediation.py \
  tests/test_ibkr_supervised_lifecycle_high_boundary.py \
  tests/test_ibkr_financial_coverage.py tests/test_ibkr_financial_coverage_m301.py \
  tests/test_ibkr_execution_admission.py tests/test_ibkr_paper_readiness.py \
  tests/test_ibkr_supervised_exposure.py tests/test_fake_execution.py \
  tests/test_durable_execution.py tests/test_pinned_execution.py \
  tests/test_reconciliation.py tests/test_financial_trust.py tests/test_local_inventory.py \
  --basetemp=/private/tmp/alphaforge-m5-verification/tmp/sdk-final
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m5-verification/deny.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  TMPDIR=/private/tmp/alphaforge-m5-verification/tmp \
  .venv/bin/python -I -B /private/tmp/alphaforge-m5-verification/run_portable.py current \
  tests/test_ibkr_observations.py tests/test_ibkr_callback_bridge.py \
  --basetemp=/private/tmp/alphaforge-m5-verification/tmp/portable
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The harness is adapted from the prior M4 OS-denial runner with a new source root,
artifact directory and module import check. Original audit files are untouched.
The portable runner removes only SDK/FakeSocket stage and fixture injection.
Both use macOS Seatbelt network denial, credential read denial, only necessary
temporary write access, scrubbed environment, isolated Python, disabled pytest
plugin autoload and a second Python socket audit hook. Actual SDK staging checks
the unchanged 235-file manifest and pinned protobuf 7.36.2. Ordinary pytest skips
the six opt-in SDK cases if fixtures are absent; this is not the verified final
invocation. No unrelated full suite, network acquisition or real Broker action.

Logs at `/private/tmp/alphaforge-m5-verification/`: `focused.log` (49),
`focused2.log` (62), `regression.log` (initial mixed-harness failures),
`sdk-final.log` (2,111), `portable-final.log` (362); `run.py`,
`run_portable.py`, `deny.sb` and fictional temporary databases remain outside Git.
Native evidence source bytes are retained by the existing journal. Normal
projection tests compare original database bytes unchanged; crash cases allow
SQLite's existing rollback handling without deleting or repairing sidecars.

Remaining blockers: authenticated current Broker/Paper identity; independently
complete execution, liability and external-activity history; supported price,
correction and fee-finality semantics; all-fill fee upper bounds; verified owned
and unreserved inventory; accepted settlement/booking/reservation-release and
real recovery contracts; account-wide fencing/clone/rollback defenses; accepted
financial policy and fresh independent SELL consent. SQLite is not atomic with
Broker network activity. Supervised Exposure remains PROPOSED / NOT ACCEPTED.
Local implementation is ready for independent Astra High audit, which is pending;
no independent acceptance or investor approval is claimed. Only local commits
are authorized; no push, PR creation or merge. Zero spending.

**Funding Admission: NO-GO. Paper Execution: NO-GO. Live Trading: NO-GO.**

## Module 4 final HIGH counterexample coverage (2026-11-15)

Verified clean branch `feature/ibkr-supervised-order-lifecycle-v1` at exact
remediation HEAD `e35935f3b405a69ce3526e99448945122f0e9d0b`, direct parent
`18f12f67bf032913cfd432f32b98857aa6fe56ba`, and Base
`1b247b2776ca70f776ab4579122034f2fbe04486`. Read both original failing tests and
independent findings. This milestone changes only a new test file
`tests/test_ibkr_supervised_lifecycle_high_boundary.py`, the lifecycle document
and this progress record. All production code, the original 85 tests, previous
112 remediation tests, financial contracts and `uv.lock` are unchanged.

Both original HIGH failures are classified as obsolete harness preconditions:
NOW+12 consent exceeds the corrected NOW+3 evidence deadline, so approval raises
STALE at NOW+2 before permit issuance/admission, with zero emissions. Their
original final zero-send assertions no longer execute. They also assert the
obsolete strict inequality between actual and advertised expiry. The new tests
explicitly verify this early rejection and do not turn the historical FAIL into
a PASS by editing its script or assertions.

Separate D2/D4 replacement cases use original source times and legitimate consent
bounded by the public deadline: NOW+12 on rejected code, NOW+3 on corrected code.
Both versions successfully approve and reach the original transport wait. At
NOW+4 each rejected case emits once and fails the zero-send assertion; each
corrected case returns STALE/NOT_SENT with zero emissions and no successful
admission. Observers prove that the dispatch thread re-runs the original M3
evaluator after expiry; an unrelated main-thread assessment is not enough.

The new 20-case matrix covers A/B/D with 12 cases: two source dimensions x three
seams (transport wait, committed PREPARED, final admission) x equality/after
expiry. C has two explicit early-rejection/unreachability tests; E/H have two
post-admission-expiry/unknown-recovery tests; F/G/H have four Stop-order/recovery
tests. Recovery reproduces exact results, retains possibly-sent reservations,
starts killed and never re-emits. Duplicate consumed permits reject.

For C, accepted consent requires A <= E, expired evidence requires t >= E and
valid consent requires t < A. Therefore valid consent with expired original
evidence is unreachable under coherent clocks and the unchanged, bound plan.
Tests reject overlong original consent and then accept consent at the corrected
bound; no source refresh or authorization extension is used. Existing tests
continue to cover every D2/D4 acquisition, covered-from, explicit expiry and
shorter-policy bound. Detailed A-H matrix and per-original mapping are in
`docs/IBKR_SUPERVISED_ORDER_LIFECYCLE_V1.md`.

Actual verification:

| Selection | Result |
| --- | --- |
| Final new matrix against exact rejected source | **18 failed, 2 passed**, 1.55s; all 12 pre-admission cases reached zero-send assertions and each observed one emission |
| New matrix on corrected source, before adding admission-return observers | **20 passed**, 1.79s |
| Final new matrix within affected regression after adding observers | **20 passed** |
| Final affected regression including original 85 and previous 112 cases | **1,134 passed**, 18.80s; zero skipped, two existing dependency warnings |
| Unchanged original independent script on unchanged corrected production | **47 passed, 2 failed**, 2.23s; four MEDIUM cases still pass, two HIGH approval-stage failures retained |
| Ruff, format and diff checks | Passed |

Rejected failures also include two old overlong approvals accepted, two stale
post-admission observations confirmed, and two Stop-before-admission emissions.
The two Stop-after-admission cases pass on both revisions. No failure was skipped
or timeout increased. An initial new-test run was 18 passed / 2 failed because
its observer passed an outward copied order to the canonical identity-only
lookup. The observer now obtains the canonical order via the existing core
lookup; production authorization checks remain unchanged. Logs preserve that run.

The comparison uses `git archive --format=zip
18f12f67bf032913cfd432f32b98857aa6fe56ba src`, extracted outside Git at
`/private/tmp/alphaforge-m4-independent-audit/high-boundary-rejected-18f12f6`.
Its lifecycle source bytes were compared directly with `git show` and have SHA256
`6a74b0cd3a0113b78dedafd43a5e061939b3bf92b448fb69de6e0ad4fc19863b`.
A separate copy of the original runner changes only its imported source root and
adds the revision label. Original runner, sandbox, report and scripts are intact.
Both executions use the same current test file, original fixtures, pinned SDK,
FakeSocket and locked Python 3.12.16 / pytest 9.2.0 environment. The sandbox
verifies network bind, credential-canary read and repository-write denial before
project imports, with a second Python socket audit denial. No real Broker data,
connections, order placement or spending occurred.

Logs: `/private/tmp/alphaforge-m4-high-coverage/{rejected-final,regression-final,
original-final}.log`; intermediate `corrected-initial.log`, `corrected-matrix.log`
and `rejected-matrix.log` remain. Historical logs were not overwritten:

```text
original-before.log       437ebe4e41f3b545b69c941d3601417cd4c08ea9354e1ff2df7ca6d3e002f86c
original-after-final.log  848bf6aa549211ccade1d6c05af51096b2f761ebd5f263b0ab519448511f5f08
```

Their directory is `/private/tmp/alphaforge-m4-remediation`. Original audit
script/report/runner/sandbox hashes still match the preceding milestone.
Reproduction from the feature worktree:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m4-independent-audit/deny.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  TMPDIR=/private/tmp/alphaforge-m4-independent-audit/tmp \
  .venv/bin/python -I /private/tmp/alphaforge-m4-independent-audit/run.py \
  tests/test_ibkr_supervised_lifecycle_high_boundary.py
```

For rejected source, substitute the copied runner at
`/private/tmp/alphaforge-m4-independent-audit/high-boundary-rejected-18f12f6/run.py`.
For original history, substitute the test path with the untouched
`/private/tmp/alphaforge-m4-independent-audit/test_independent_m4.py`. The final
combined selection is the new test file plus the nine-file affected selection
listed in the previous milestone. No unrelated full suite was rerun.

Local coverage now demonstrates the originally vulnerable D2/D4 boundary is
rejected before admission under legitimate inputs. This is not an independent
closure or acceptance verdict. The original audit FAIL and real execution gaps
remain; independent Astra High targeted re-audit is ready but outstanding.
Final validation, admission and emission remain separate events, with the
previously documented scheduling/TOCTOU and network non-atomicity limitations.
Funding Admission, Paper Execution and Live Trading remain **NO-GO**. Exposure
remains **PROPOSED / NOT ACCEPTED**. No push, PR, merge or permission activation.

## Module 4 M4-A01/A02 targeted remediation (2026-11-15)

Local implementation only, pending independent Astra High targeted re-audit.
The original independent verdict remains **Security Acceptance: FAIL / PR
DELIVERY: NO-GO** for rejected commit
`18f12f67bf032913cfd432f32b98857aa6fe56ba`. No reviewer acceptance is claimed.
Funding Admission, Paper Execution and Live Trading remain **NO-GO**; Supervised
Exposure remains **PROPOSED / NOT ACCEPTED**. Zero spending, no real authorization,
Broker connection, private Broker evidence, push, PR, merge, rebase or history rewrite.

Before production edits, verified a clean worktree on
`feature/ibkr-supervised-order-lifecycle-v1` at
`/private/tmp/alphaforge-ibkr-supervised-order-lifecycle-v1`, exact rejected HEAD
above, with direct parent and merge-base
`1b247b2776ca70f776ab4579122034f2fbe04486` (the requested Base). Read the full original
independent report/scripts, M3 evaluator and pinned dispatch implementation.
Reproduced all six original counterexamples before changing production code.
The local remediation commit follows the rejected commit without rewriting it.

Only four files change: `src/alphaforge/ibkr/supervised_lifecycle.py`, new
`tests/test_ibkr_supervised_lifecycle_remediation.py`,
`docs/IBKR_SUPERVISED_ORDER_LIFECYCLE_V1.md`, and this progress record. The original
85-case suite, M3 evaluator/contracts, shared Risk/Kill Switch/dispatch/storage,
native IBKR evidence/recovery, dependencies and `uv.lock` remain unchanged.

M4-A01: each original D2/D4 source contributes
`min(provenance.started_at, covered_from) + min(policy.max_age, limits.max_state_age)`
and its explicit provenance expiry. `covered_from` remains an age origin.
The full unchanged M3 evaluator runs again after durable PREPARED declaration
and at final pre-admission validation. A fresh clock pair after evaluation checks
all aggregated original deadlines and exact M3 UTC/nanosecond agreement. Equality
rejects; consent cannot extend the deadline. No source timestamp is refreshed.

M4-A02: the M4-only adapter/core subclass reuses the existing `DispatchControl` G
lock. Stop/revoke/invalidate/close fence G before waiting for the writer. Stop
wins G: zero emissions. Admission wins G: at most one possible emission; later
Stop cannot retract it or relabel it NOT_SENT. Actual ordering is durable
START/PREPARED declaration -> final validation -> G admission -> Fake sent-list
append -> optional BROKER/DONE. This does not add HTTP-v2's second decision
commit. The new `offline-supervised-slot-admission-v1` journal profile records
its additional clock/Stop/rearm trace through existing markers; complete replay
uses recorded decisions, while interrupted declaration-only recovery remains
conservative. Legacy profile journals retain their original replay semantics.
No schema, economic ledger or real transport was added.

A new expiry-after-admission test exposed an adjacent recovery defect: a live
post-emission evidence-clock failure could otherwise persist an error with an
attempted order but no replayable result. The M4 adapter now records canonical
UNCERTAIN/POTENTIALLY_SENT, retains reservations, leaves Kill Switch on and blocks
retry. Storage failures still fence; replay mismatches are not swallowed. This
issue was corrected and covered by successful recovery tests, not left unresolved.

Actual verification (all test runs use fictional evidence and pinned SDK/FakeSocket):

| Selection | Result |
| --- | --- |
| Unmodified independent audit, rejected HEAD, before edits | **43 passed, 6 failed**, 2.02s; two HIGH stale sends and all four MEDIUM Stop races reproduced |
| Unmodified independent audit, final correction | **47 passed, 2 failed**, 2.20s; four MEDIUM cases pass unchanged; two HIGH cases reject earlier at approval |
| Final focused plus directly affected regressions | **1,114 passed**, 16.94s; zero skipped, two existing exchange_calendars/NumPy timedelta warnings |
| Original Module 4 suite within that combined run | **85 passed**, unchanged |
| New deterministic remediation suite within that combined run | **112 passed** |
| Ruff check, Ruff format check, whitespace diff check | Passed; 266 Python files already formatted |

The two unchanged HIGH scripts request NOW+12 consent despite the corrected
NOW+3 financial deadline, so `approve` raises `fake_evidence_stale` before any
send. They also assert the obsolete advertised-deadline inequality. Their
pytest failures are **not counted as passes** or as executed post-fix wait
assertions. Separate new tests assert early rejection and exercise D2/D4 waits
with valid bounded consent. Original scripts/assertions/timeouts are unchanged.

The 112 new cases include 56 D2/D4 timing cases (covered-from, acquisition,
explicit expiry and shorter policy across seven stages), eight valid last-
microsecond cases, two evaluator-duration cases, two early consent rejections,
two post-admission expiry/recovery cases, three clock divergences, four changed
scope cases, 28 Stop/arbitration/persistence interleavings with recovery and
duplicate rejection, plus five crash/commit/unknown cases and two legacy replay
cases. No negative case is skipped or timeout increased.

Combined selection: `test_ibkr_supervised_lifecycle.py`,
`test_ibkr_supervised_lifecycle_remediation.py`, `test_ibkr_financial_coverage.py`,
`test_ibkr_financial_coverage_m301.py`, `test_ibkr_execution_admission.py`,
`test_ibkr_supervised_exposure.py`, `test_fake_execution.py`,
`test_durable_execution.py`, and `test_pinned_execution.py`. These cover relevant
Risk reservations, Kill Switch, persistence/crashes and DispatchControl behavior.
No unrelated full suite was rerun. Python 3.12.16 / pytest 9.2.0 used the existing
locked environment; no dependency or lockfile edits.

Each process used the original macOS sandbox profile, empty environment,
isolated Python, disabled plugin autoload and socket audit denial. Before
project imports the runner actually verified OS denial of network bind,
credential-canary read and repository write. Test databases/logs stay outside
Git. Original audit artifacts remain at
`/private/tmp/alphaforge-m4-independent-audit`; unchanged SHA-256 values:

```text
test_independent_m4.py  13ca635fe8e40b0d036c48c7b0bd89b376161c9f7405173489fd993174afff4a
REPORT.md              8660ba7538f81f1db534d234123c06e965f1c2b0cc46dd8f1eea8bab1acf1331
run.py                 b55a9ce5be96f2f1fa71c9f699f03780f4d90576b5d310eb42ad50c03365fa47
deny.sb                e015767fb633593da8cc85298fcf10e49e3e446fdd775d5feb1a7ddf8c1593fe
```

Reproduction command from the independent worktree (replace the final path with
the combined selection above for affected regressions):

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m4-independent-audit/deny.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  TMPDIR=/private/tmp/alphaforge-m4-independent-audit/tmp \
  .venv/bin/python -I /private/tmp/alphaforge-m4-independent-audit/run.py \
  /private/tmp/alphaforge-m4-independent-audit/test_independent_m4.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

Logs are in `/private/tmp/alphaforge-m4-remediation`: `original-before.log`,
`original-after-final.log`, and `regression.log`. Intermediate runs are retained:
`original-after-initial.log` (132 passed, two early HIGH approval failures),
`matrix-initial.log` (93 passed, nine failures: seven synthetic fixture contract
inconsistencies corrected, two post-emission recovery failures fixed), and
`matrix-second.log` (102 passed before ten additional boundary cases).

Remaining limits: the final freshness sample, local G decision and sent-list
append are distinct. Scheduler/clock progress after a valid admission cannot be
retracted; no hard real-time or real Broker network atomicity is claimed.
`FakeRequest.at` is the inherited authorization sample, not independent physical
emission time. Interrupted commitments retain conservative reservations. All
original real identity, consent, financial proof and settlement/recovery gaps
remain. No other newly observed finding remains unresolved in local testing;
independent targeted re-audit and security acceptance are still outstanding.

## Module 4 offline supervised order lifecycle V1 (2026-11-15)

Before implementation, GitHub main was verified at the requested Base
`1b247b2776ca70f776ab4579122034f2fbe04486`; PR #64 was merged to that SHA.
Post-merge push CI run `43808922212` completed successfully, including Tests and
Ruff job `133105972005` and Frontend verification. A fresh independent branch
`feature/ibkr-supervised-order-lifecycle-v1` and worktree
`/private/tmp/alphaforge-ibkr-supervised-order-lifecycle-v1` were created at Base.
The original main worktree and existing feature history were preserved.

Inspection identified that M1/M2/M3 already provide pure raw-evidence consistency,
and FakeExecutionAdapter/DurableExecutionCore already own Risk reservations,
Kill Switch, exact fake permit lifecycle, canonical SQLite persistence and crash
replay. Existing HTTP/owner coordination is profile-specific and BUY-only.
This module composes the existing evaluators, PreparedOrder/OperatorApproval,
FakePermit, one-time registry, fake owner/lease and canonical journal; it changes
no existing financial, persistence, codec, native-evidence or execution module.

The new `ibkr.supervised_lifecycle` privately owns one fresh canonical fake core
and one exact order slot. It binds complete original synthetic evidence,
account/session/owner/lease/policy/round/side, exact prepared order, operator and
approval timing. The durable header records the plan fingerprint; the existing
approval records the exact synthetic approval digest. It rejects mutation,
missing/conflicting evidence, duplicate keys/approvals/sends and stale ownership.
Original UTC and monotonic evidence deadlines survive final persistence/lock
waits. Stop, revoke, close and explicit reconnect invalidation prevent future
handoff without erasing a possibly sent attempt. No executable IBKR issuer,
transport, network switch or automatic retry was introduced.

The Fake UUID account and fictional Paper account label are explicitly mapped
through the synthetic database/lease commitment; neither original validator was
weakened. Restart uses unchanged deterministic recovery, clears permits, leaves
Kill Switch ON and exposes only results/reservations through the new recovery
surface. A partial/unknown/terminal fake outcome never releases reservations.
One-share nonterminal partial fills are rejected; valid multi-share partial
behavior is covered by the unchanged fake/durable regression tests.

SELL uses its own synthetic ownership/account baseline and new consent. It does
not inherit a BUY approval or infer settled shares from a fake fill. Sequential
BUY-to-SELL settlement, global round uniqueness across databases and real
reconciliation/recovery are intentionally unsupported. The detailed integration
inventory, Real Paper Execution Gap Matrix and smallest future settlement/round
ownership decision are in `docs/IBKR_SUPERVISED_ORDER_LIFECYCLE_V1.md`.
Original private evidence remains operator-retained; persisted fingerprints do
not reconstruct it or authenticate it. SQLite and remote sends are not atomic.

Actual verification:

| Selection | Result |
| --- | --- |
| Initial focused integration milestone | 57 passed, 2.12s |
| Expanded focused checks before final deadline/close coverage | 82 passed, 2.83s |
| Final implementation plus directly affected regressions | **1,584 passed**, 38.61s, 0 skipped; 2 existing dependency warnings |
| Final 85-case module suite after strengthening binding mutations at dispatch | **85 passed**, 3.01s, 0 skipped/warnings |
| Ruff lint / format and staged whitespace checks | Passed |

The combined selection includes the new 85 cases plus
`test_ibkr_{supervised_exposure,execution_admission,financial_coverage,
financial_coverage_m301,paper_readiness}.py`, `test_fake_execution.py`,
`test_durable_execution.py`, `test_coordination.py`,
`test_coordination_refresh_close.py`, `test_owner_session.py` and
`test_owner_session_safety.py`. The warnings are the existing
exchange_calendars/NumPy timedelta deprecations. No unrelated full suite was run.
Production code was unchanged between the combined regression and final focused
run; only eight existing test cases were strengthened to exercise dispatch.

Each test process ran under macOS sandbox-exec network and credential/private
source read denial, empty environment, isolated Python, and disabled plugin
autoload. Before project import, the runner actually verified loopback-bind
PermissionError and a denied fictional sensitive-file canary, then installed a
Python socket audit denial. Native readiness/configuration used the existing
pinned SDK 1052.1, decoder, CallbackBridge and FakeSocket with fictional inputs.
No Broker credentials, real account evidence, Broker connection or order was used.
Ordinary pytest skips the opt-in SDK integration when its explicit fixtures are
absent; such skips are not counted as passes. The actual runs above supplied them.

`uv sync --locked --offline` succeeded using the existing local cache. The first
attempt with a fresh temporary cache lacked pyarrow; the default-cache attempt
needed sandbox permission for its cache lock. The initial nested sandbox-exec
attempt was blocked by the outer sandbox; the successful runs used an approved
invocation of the explicit OS denial profile. Initial fixture-development failures
were resolved locally, including Fake UUID versus Paper-label mapping. No failed
attempt is represented as successful verification.

Reproduction artifacts are outside Git at `/private/tmp/alphaforge-m4-verification`:
`offline.sb`, `run.py`, `regression.log`, `focused-final.log`, `collection.log`.
Use this command from the independent worktree:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m4-verification/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /private/tmp/alphaforge-ibkr-supervised-order-lifecycle-v1/.venv/bin/python -I \
  /private/tmp/alphaforge-m4-verification/run.py tool \
  tools/verify_ibkr_supervised_lifecycle.py --sdk-source \
  '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

Append test paths for the combined selection. Lint/format commands are
`.venv/bin/ruff check .` and `.venv/bin/ruff format --check .`.
Python 3.12.16, pytest 9.2.0, Ruff 0.17.4 and protobuf 7.36.2.
The committed `uv.lock` is unchanged, SHA256
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.

Delivery scope is exactly five files: the new lifecycle module, its test suite,
its opt-in verification tool, its architecture/gap document, and this progress
entry. Local commit only; no push, PR or merge. Independent audit remains pending;
no independent security or financial acceptance is claimed. D2/D4 positive
funding admission remains unavailable, and Supervised Exposure remains
PROPOSED / NOT ACCEPTED. Research capital USD 2,000 and development ceiling USD
300 remain separate; spending authorized/performed is zero.

**Funding Admission: NO-GO. Paper Execution: NO-GO. Live Trading: NO-GO.**

## Module 3 M3-01 MEDIUM diagnostic-completeness remediation (2026-11-15)

Verified the existing branch `feature/ibkr-financial-evidence-gate-v1` and clean
worktree `/private/tmp/alphaforge-ibkr-financial-evidence-gate-v1` at rejected HEAD
`d168eeb7745a7bc4aa612a6a8924a9338217b226`. Its direct parent and merge-base with
the expected Base are `40f40ee6aa9ba9a33dbd54666f5b08d19cfab0a0`.
No reset, rebase or history replacement was performed. Existing audit/progress
history remains intact. Authorization is local offline correction/testing/commit
only; no remote check or remote mutation is required for this remediation.

Before modifying production code, located the original fictional audit at
`/private/tmp/alphaforge-m3-independent-audit/test_independent_m3.py` and copied it
byte-for-byte to `/private/tmp/alphaforge-m301-remediation/`. Original and retained
copy SHA256: `7aa7835cce8c74de74c332b3dee4ab9420247c977300b694d52401cc7d2fe4a5`.
Reproduced **8 failed, 129 passed** in 0.59s on the rejected source. Each of the
four D2 and four D4 missing-foundation counterexamples returned only
INDETERMINATE/MISSING for its affected dimension and lost the expected blocker.
A recording-only pytest wrapper saved actual public findings without changing
fixtures, input values, original assertions or results. An initial collection
attempt stopped before tests because pytest scanned a denied unrelated temporary
canary; rootdir/confcutdir were then bounded explicitly, with OS denial unchanged.
That harness failure is retained separately as `collection-denial.log`.

The minimum production correction is confined to `financial_coverage.py`:
missing foundation still emits MISSING; present supplementary records and their
own sources are checked independently. Source binding, existing SDK 1052.1 scope,
clock, freshness, publication/correction and role checks remain active. Paired
provenance/coverage equality, observed-zero extraction and total fee-bound
comparison run only with the needed actual foundation. Missing paired data is
never fabricated, treated as equal or replaced with zero. Existing finding
aggregation, completion rules, outcome precedence and report serialization code
are unchanged. Structural invalidity continues to fail closed under the existing
validator, not through a new permissive parser or authenticated evidence path.

The original audit file ran unchanged after correction: **137 passed**, 0.52s.
All eight original failures now have BLOCKED affected-dimension and aggregate
outcomes while retaining MISSING/INDETERMINATE. D2 adds EXPOSURE for positive
unpublished, unresolved, known external activity and known activity timestamp
cases. D4 adds BLOCKED INCOMPLETE for missing/delayed fees, CONFLICT for plan/route
mismatch, and UNSUPPORTED for claimed fee finality. Full before/after public
findings are retained in `before-findings.json`, `after-findings.json` and
`comparison.json`; the documentation contains the exact eight-case matrix.
The original fourth D2 case is known activity with absence=false; the separately
requested contradictory absence=true case is an additional test and yields
INVALID with EXPOSURE and CONFLICT still present.

Actual verification, all with fictional inputs and OS network/credential denial:

| Selection | Actual result |
| --- | --- |
| Unchanged original independent audit, before | 8 failed, 129 passed, 0.59s |
| Same original independent audit, after | **137 passed**, 0.52s |
| Original 126 focused cases plus new 80 M3-01 cases | **206 passed**, 1.23s |
| Directly affected financial-contract regression selection | **892 passed**, 2 existing dependency deprecation warnings, 3.82s |
| Repository Ruff lint/format and Git whitespace checks | Passed; 261 Python files formatted |

The original focused test file is unchanged (SHA256
`aa041e3d591bada1fec1446e27f926dd4955577a7153dcbe3cde0e6b748ef514`).
The new `test_ibkr_financial_coverage_m301.py` preserves the auditor's helper and
two counterexample functions, including fixtures/mutations/assertions, verified
by AST equality. Its 80 cases include the 16 original missing/present controls,
multiple blockers, unknowns, valid/conflicting pairs, absent supplementary data,
malformed/unsupported fields, source binding/time/SDK/authenticity checks with
and without foundation, conditional fee-bound comparison, public serialization
and order-independent precedence. No existing assertion was weakened.

The 892-test selection was `test_ibkr_{execution_admission,supervised_exposure}.py`,
`test_financial_{graph,types,content,evidence,trust}.py`,
`test_paper_spending_cap.py` and `test_spending_cap_coverage.py`.
The two warnings are existing exchange_calendars/NumPy timedelta deprecations.
No unrelated full suite or native SDK/readiness rerun was performed; those
implementations and acquisition paths were unchanged.

Reused the locked worktree .venv: Python 3.12.16, pytest 9.2.0, Ruff 0.17.4.
No dependency or uv.lock change. The lock SHA256 remains
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.
Every test process used sandbox-exec, an empty environment, Python -I, disabled
bytecode/plugin autoload, explicit worktree imports and no pytest cache provider.
The runner verified OS loopback bind denial and fictional sensitive-file read
PermissionError before installing Python socket audit denial. Network, credential
and private account/configuration paths remain denied. No TWS connection, real
account/financial evidence, Broker request or paid service was accessed.

Reproduction artifacts in `/private/tmp/alphaforge-m301-remediation/` include the
unchanged audit file, rejected source snapshot, `run.py`, `offline.sb`, recording
plugin, before/after/focused/regression logs, findings/comparison JSON and hashes.
Use the same sandbox/env/Python invocation as the previous M3 entry, substituting
this artifact directory. Run `pytest -q -p no:cacheprovider` with the focused or
regression selections above. For the unchanged audit file, additionally use
`--rootdir=/private/tmp/alphaforge-m301-remediation
--confcutdir=/private/tmp/alphaforge-m301-remediation -p capture_findings
--diagnostics-output=/private/tmp/alphaforge-m301-remediation/after-findings.json`
and its absolute test-file path. Exact original artifacts and rejected commit
remain available for the independent targeted re-audit.

Independent Astra High targeted re-audit is **pending**; local verification is
not re-audit acceptance. Contract A/B, IBKR budget semantics, ADR decisions,
Supervised Exposure proposal status, Risk, Kill Switch, source authenticity,
financial persistence and recovery boundaries remain unchanged. Independent
D2/D4 proof is still unsupported, every authority field remains false and no
permit is created. No push, PR or merge. Stop after the local remediation commit.
**Funding Admission: NO-GO. Paper Execution: NO-GO. Live Trading: NO-GO.**

## Module 3: financial evidence coverage architecture milestone (2026-11-15)

Verified latest GitHub main, local main and origin/main equal the requested Base
`40f40ee6aa9ba9a33dbd54666f5b08d19cfab0a0`. Its push-triggered CI #115
(run `43802223556`) completed successfully. Started from a clean worktree on the
new independent branch `feature/ibkr-financial-evidence-gate-v1` at
`/private/tmp/alphaforge-ibkr-financial-evidence-gate-v1`; no conflicting local
changes were present in this task's worktree.

Inspected the required ADRs, contracts, actual IBKR evaluators, financial types
and shared Risk implementation. Scope decision: implement pure declared-scope
D2/D4 coverage diagnostics by composing the existing IBKR evaluator; independent
liability completeness and fee applicability/bound proof remain unsupported.
The A/B/C/D/E evidence classification and explicit D2/D4 decision matrix are in
`docs/IBKR_FINANCIAL_EVIDENCE_COVERAGE_V1.md`. No alternate financial profile is
accepted; Contract A/B, the IBKR simulated budget and the proposed supervised
exposure status remain unchanged. No Broker collection or execution is added.

Initial implementation adds one pure bounded module and fictional adversarial
tests. Preliminary focused verification passed 98 tests under OS network and
credential-read denial. A later regression command referenced a nonexistent
`test_financial_admission.py`; collection stopped with no tests run, and the
selection was corrected. Final expanded verification is recorded below when
complete; preliminary results are not final audit acceptance.

`uv sync --locked --offline` succeeded using local cached packages, creating an
independent worktree .venv without a network download or main-environment change.
No dependency/lock edits, spending, push, PR, merge or Broker operation occurred.
Funding Admission, Paper Execution and Live Trading remain **NO-GO**.

### Module 3 final local verification and audit handoff (2026-11-15)

Delivered `src/alphaforge/ibkr/financial_coverage.py`,
`tests/test_ibkr_financial_coverage.py`, the D2/D4 decision matrix/API document,
and this progress record only. The module composes the unchanged IBKR budget
assessor and reuses its exact schema, fee categories, bounded Decimal types,
context hashing and Risk path. It preserves source scopes/timestamps, explicit
unknowns, all gross liabilities, account/plan/route/side applicability and
per-order/per-fill/correction coverage. A supplementary declared cent-minimum
floor rejects contradictory total fee bounds; it never derives a future upper
bound. Independent D2/D4 proof dimensions always remain INDETERMINATE. Every
admission/authentication/execution flag is permanently false; no permit exists.

Actual verification under OS network and credential/private-source read denial:

| Selection | Actual result |
| --- | --- |
| Final expanded `test_ibkr_financial_coverage.py` | **126 passed**, 0.85s, no warnings/skips |
| Financial/contract regression combination, including the then-current 115 M3 tests | **1,244 passed**, 52 dependency deprecation warnings, 6.00s, no skips |
| Existing pinned SDK 1052.1 / FakeSocket Paper readiness verifier | **360 passed**, 1.37s, no warnings/skips |
| Repository Ruff lint / format and Git whitespace checks | Passed; 260 Python files formatted |

The 1,244-test selection was `test_ibkr_{financial_coverage,execution_admission,
supervised_exposure}.py`, `test_financial_{graph,types,content,evidence,trust}.py`,
`test_paper_spending_cap.py`, `test_spending_cap_coverage.py`, and
`test_readiness.py`. It contains 1,129 existing regression cases and 115 M3 cases.
The subsequent 126-case focused run added 11 tests only; production code was
unchanged after the successful combination/native regressions. The 52 warnings
are existing exchange_calendars/NumPy timedelta deprecations. No unrelated full
suite, real account acquisition or Broker networking was performed.

Final adversarial cases include missing/nonzero/unpublished obligations,
publication/interval gaps, historical reports and zero snapshots, outside orders
after observation, source duplication/conflicts, rollback/expiry, unsupported
account status/currency/contract, every missing fee category, both BUY/SELL,
account/session/owner/plan/route mismatches, Fixed/Tiered ambiguity, repeated-fill
minimum charges, late/missing/corrected fees, unproved upper bounds, forged
source/authentication labels, and failed promotion into funding/execution.
Report mutation/empty/duplicate findings, bounded fields, exact Decimal context,
side-effect/clock denial and deterministic content recomputation are also tested.

Every test process used `/usr/bin/sandbox-exec`, empty environment, Python `-I`,
disabled bytecode/plugin autoload, and the independent locked worktree .venv.
Before project import, the retained runner verified OS loopback-bind refusal and
PermissionError on a denied fictional sensitive-file canary, then installed a
Python socket audit denial. The profile denies network access and reads of
credential/configuration/keychain locations, .env, Jts and private main data.
The native verifier stages only the existing pinned official SDK source and uses
fictional FakeSocket callbacks. No private account material was read.

Reproduction artifacts remain outside Git at
`/private/tmp/alphaforge-m3-verification`: `run.py`, `offline.sb`,
`financial.log`, `readiness.log`, `focused.log` and `source-hashes.txt`.
Commands use this prefix (runner modes are `pytest` and `tool`):

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-m3-verification/offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /private/tmp/alphaforge-ibkr-financial-evidence-gate-v1/.venv/bin/python -I \
  /private/tmp/alphaforge-m3-verification/run.py
```

Append `pytest -q` and the selections above. For native readiness append
`tool tools/verify_ibkr_paper_readiness.py --sdk-source
'/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'`.
Run `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .` and
`git diff --check` from the independent worktree.
Python **3.12.16**, pytest **9.2.0**, Ruff **0.17.4**, protobuf **7.36.2**.
The original committed uv.lock is unchanged, SHA256
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.

The artifact is ready to submit for independent Astra High offline code audit;
no audit has been performed or accepted in this task. Authentic current Paper
identity, authoritative liability/publication/correction completeness, outside
activity continuity, applicable all-fill fee bounds and real execution/recovery
remain external blockers. Any narrower financial profile/reserve interpretation
requires separate explicit architecture acceptance; it remains **PROPOSED /
NOT ACCEPTED**. Contract A/B, existing IBKR semantics, ADR decisions, Risk,
Kill Switch, idempotency and durable recovery remain unchanged.
Stop after local implementation, testing and commit. No push, PR, merge or Broker
operation. **Funding Admission: NO-GO. Paper Execution: NO-GO. Live Trading: NO-GO.**

## Module 2 PRR-01 MEDIUM targeted report-contract remediation (2026-11-15)

Verified the clean existing worktree
`/private/tmp/alphaforge-paper-identity-readiness-v1` on
`feature/ibkr-paper-identity-readiness-v1`. HEAD was exactly the rejected
`cd89ff0b5292c1ced36ce8ce1839a523596139aa`, whose direct parent and merge-base
were the requested Base `4d177afde740e99617cde72576eeec9f8a8da646`.
This local remediation preserves that rejected commit and all prior audit/history
entries; it does not rewrite history or claim independent acceptance.

Before production edits, executed the original independently supplied reproduction
unchanged: `report = ReadinessReport(()); print(report.to_json())` (with its
original import). Confirmed PRR-01: environment, session, configuration, source
and freshness incorrectly serialized as CONSISTENT_UNVERIFIED with no findings.
Paper and runtime were UNKNOWN; authority flags were false. The same unchanged
script after the fix reports all seven dimensions UNKNOWN, still with an empty
findings array and all flags false. Original script, rejected source snapshot,
source hash, exact before/after stdout, runner and OS denial profile are retained
outside Git in `/private/tmp/alphaforge-prr01-remediation`. The original rejected
Git source remains independently recoverable from the preserved parent.

The correction is limited to `paper_readiness.py`'s report boundary and completed
assessment summarization. Missing dimensions now remain UNKNOWN. Both public
JSON and per-dimension reads revalidate exact report/finding schemas; malformed,
mutated and subclassed report structures reject reads. Duplicate/conflicting
dimension findings become INVALID, including aggregate runtime. A positive
consistency result requires an explicit `required_checks_completed` finding;
Paper/runtime cannot become positive even with that code. Invalid/blocked
dimensions propagate into runtime for directly constructed reports too.

Existing checks are unchanged. Only normal completion of all assessment branches
can produce explicit positive findings where no conservative diagnostic exists;
missing-evidence branches and exceptions do not fabricate success. Internal
multi-diagnostic results are summarized by selecting one actual strongest finding
per dimension with a stable tie-break, preserving conservative outcomes and
legitimate evaluated consistency. Public summaries intentionally retain one
representative diagnostic rather than every internal diagnostic. Caller-created
completion claims remain unverified data, not authenticated evaluation receipts.

Appended adversarial tests without changing any of the original 119 test cases.
New coverage includes the exact empty reproduction, every single missing
dimension, all 128 subsets of the seven dimensions, complete explicit results,
duplicates/conflicts across all dimensions, malformed/mutated reports, explicit
completion-code checks, UNKNOWN/BLOCKED/INVALID runtime propagation, redaction,
and native successful/failed/interrupted assessment completion.

Actual fresh verification, all under OS network/credential-access denial:

| Selection | Result |
| --- | --- |
| Pinned SDK 1052.1 / FakeSocket readiness suite | **360 passed**, 1.36s (119 original + 241 new cases) |
| Direct H1 configuration evidence regression | **73 passed**, 0.11s |
| H1 readback regression, including H1-RB-01 protections | **101 passed**, 2.21s |
| H1 Real Gate regression, including H1-RG-01 protections | **128 passed**, 2.61s |

Total: **662 passed**, no skips or warnings. Before/after reproduction commands
also exited successfully. Repository Ruff lint and format checks passed, as did
whitespace diff checks. No unrelated complete suite or PaperCoordinator rerun was
performed: its implementation and shared boundaries were not changed.

Verification reused the prior isolated runner/profile and existing environment:
Python 3.12.16, pytest 9.2.0, Ruff 0.17.4, protobuf 7.36.2 and the unchanged
committed uv.lock. `sandbox-exec` used an empty environment, Python `-I`, disabled
pytest plugin autoload, and no bytecode. Each process verified OS loopback-bind
and fictional sensitive-file read denial before installing Python socket audit
denial. SDK staging retained the original source/setup pins. All evidence was
fictional; no real Broker or private Broker evidence was accessed. The retained
`run.py` tool mode and `offline.sb` reproduce the original snippet and the four
verification tools with the same SDK path/environment described in the preceding
Module 2 entry. Logs are `before.log`, `after.log`, `readiness.log`,
`h1-evidence.log`, `h1-readback.log`, and `h1-real-gate.log` in the new directory.

A/B/C/D classification, Broker authentication isolation, H1 evidence validation,
binding/freshness/provenance checks, restart/reconnect invalidation, five false
authority flags, Risk, Kill Switch, Contract A/B and financial admission remain
unchanged. No new networking, execution, approval or permit capability exists.
Actual Paper identity, H1 operational evidence, D2/D4, liabilities, fees, external
activity and execution recovery remain independent blockers. Independent Astra
High targeted re-audit is **pending**. No push, PR, merge, TWS connection, settings
change or order occurred. Stop after local remediation, verification and commit.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## Module 2: Paper Identity & Runtime Readiness V1 (2026-11-15)

Before implementation, the connected GitHub API resolved latest `main` to
`4d177afde740e99617cde72576eeec9f8a8da646`, identical to the requested Base,
local `main` and `origin/main`. The exact merge's push-triggered
[CI #113](https://github.com/liltonyli/AlphaForge/actions/runs/43711964672)
was completed with conclusion success. Development is isolated on
`feature/ibkr-paper-identity-readiness-v1` in
`/private/tmp/alphaforge-paper-identity-readiness-v1`; the original main worktree
is unchanged. This task authorizes offline implementation and local commits only.

Added `ibkr/paper_readiness.py`, its focused tests and opt-in SDK verifier, plus
`docs/IBKR_PAPER_IDENTITY_RUNTIME_READINESS_V1.md`. The single pure module reuses
the existing Binding/Provenance/AccountIdentity contracts, ConfigurationClaim,
full raw H1 configuration verifier, official SDK pins and contract validator.
Fixtures reuse the official decoder, CallbackBridge, FakeSocket and private
evidence writer. Existing acquisition, gate/approval/lease, runtime/wire,
persistence/fencing, execution/funding, Risk, Kill Switch and Contract A/B
implementations are unchanged. No SDK or Broker allowlist was extended.

Versioned bounded snapshots separate A operator claims, B local observations,
C SDK observations and D independently authenticated facts. D has no accepted
verifier in this version. Seven separate diagnostic outcomes preserve missing
evidence and unsupported provenance; even fully consistent synthetic inputs
leave Paper identity and runtime readiness UNKNOWN. All five authority flags
are permanently false and Boolean report coercion raises. Private canonical
source equality/hashes detect corruption or disagreement, never authenticity.
Public reports contain only fixed vocabulary. Explicit H1 false satisfies at
most scoped observation consistency; real-source false retains UNKNOWN, true
blocks, and missing/conflicting/unverifiable evidence cannot grant readiness.

Exact process/build/endpoint/account/client/session/generation/connection,
owner/lease, SDK/server and configuration bindings are checked. Dual explicit
clocks, exclusive expiry, maximum age, retained prior watermarks, lifecycle
invalidations, duplicate/replayed sources and prior-attempt uncertainty fail
closed. Caller history is not independently verified. External Broker activity
remains unverified even when absence is asserted. No monitor, retry, rearm,
fence-release operation or execution permit is added. H1-RG-01 and H1-RB-01
protections remain intact.

Actual verification (all selected tests passed, no skips):

| Selection | Result |
| --- | --- |
| New pinned SDK/FakeSocket readiness verifier | **119 passed**, 0.49s |
| Existing pinned H1 configuration evidence verifier | **73 passed**, 0.12s |
| Existing pinned H1 readback verifier | **101 passed**, 2.11s |
| Existing pinned H1 Real Gate verifier, including H1-RG-01 | **128 passed**, 2.67s |
| H1 Wire/IO/Handshake/Activation/Scoped/lease/bootstrap/runtime plus execution-admission and supervised-exposure regression | **665 passed**, 1 warning, 3.24s |
| Existing direct PaperCoordinator regression | **692 passed**, 2 warnings, 50.16s |

Total: **1,778 passed**, 3 existing deprecation warnings (NumPy timedelta and
synthetic fork-from-threaded-process). The focused suite also checks corruption
of a reopened fictional `PrivateEvidence` file, malformed and injected inputs,
class promotion, Live/wrong account claims, process/listener mismatch, clock
rollback/expiry, reconnect/restart, duplicate/conflicting H1 callbacks, redaction,
side-effect denial and attempts to turn reports into permits. Preliminary new
suite runs passed 100 and 116 tests; the final 119 includes tightened evidence
expiry containment and missing-schema checks. No complete repository suite was
run because no shared implementation boundary changed.

The 665-test selection was `test_ibkr_{wire,io_ordering,handshake,activation_gate,
scoped_activation,runtime_lease,scoped_acquisition,bootstrap,runtime,
execution_admission,supervised_exposure}.py`. The 692-test selection was
`test_{transport_attachment_lifecycle,http_coordination,coordination,
coordination_refresh_close,owner_session,owner_session_safety,durable_execution,
pinned_execution,http_response_slots,http_response_snapshots}.py`.

All pytest/verifier processes ran under macOS `sandbox-exec` with OS network
denial and credential/private-source read denial, an empty environment, isolated
Python `-I`, no bytecode and disabled pytest plugin autoload. Before loading
project code, the retained runner actually checked OS loopback bind denial and
fictional sensitive-file read denial, then installed Python socket audit denial
and a 180-second watchdog. It asserted source imports from this worktree. No
real TWS/Broker process, socket, account, configuration or private Broker evidence
was accessed. Native input was solely fictional FakeSocket data using staged
official SDK **1052.1** with existing source/setup manifest pins.

Reused the existing Python environment: Python **3.12.16**, pytest **9.2.0**,
Ruff **0.17.4**, protobuf **7.36.2**. The worktree and original committed uv.lock
are byte-identical, SHA256
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.
No sync/install, dependency edit, SDK download or spending occurred. Repository
Ruff lint/format and whitespace diff checks passed. Raw test logs, runner and
OS profile remain outside Git in `/private/tmp/alphaforge-readiness-verification`.
The runner's `tool` mode accepts the four verifier paths and
`--sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'`;
`pytest` mode accepts the exact selections above. Use its retained `offline.sb`,
an empty environment with `PATH=/usr/bin:/bin`, `TMPDIR=/private/tmp`,
`PYTHONDONTWRITEBYTECODE=1`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and
`ALPHAFORGE_DENIED_CANARY=/private/tmp/alphaforge-readback-denied-canary`, then
the original worktree's `.venv/bin/python -I` to run `run.py`.

Remaining external gates are actual process/build/login/configuration/source
custody and Paper identity, current lease/session evidence, prior-attempt
recovery and external Broker activity. A separately reviewed deployment/issuer
and explicit authorization for the exact existing one-shot H1 read-only scope
plus local/private observations are required before real validation. D2/D4,
complete liabilities, applicable fees, external orders and actual execution
recovery remain independent blockers. Independent Astra High security audit is
**pending**; these are developer verification results, not collaborator approval.
No push, PR creation, merge, real connection, configuration change or order is
authorized or performed. Historical audit records below are preserved.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## PR #61 integration after PaperCoordinator PR #62 (2026-11-15)

Integrated main `9f5f8ecddaef31bcda319722d6e5724eade46d0d` into the existing
`feature/ibkr-h1-config-real-gate-v1` worktree, starting from audited H1 HEAD
`35dd116c3d2bca332507b1e669556b2873c39e4c`. Both exact remote refs and the clean
worktree were verified before the normal merge. The sole actual conflict was
`docs/PROGRESS.md`: both branches prepended historical entries. Both complete
added blocks and their common historical tail are retained byte-for-byte.
There was no Python conflict or manually edited production code. The local
merge commit retains both parents and all prior H1 and PR #62 history.

Identity checks compared all tracked `src/alphaforge/ibkr/` and `tools/` files,
plus `tests/test_ibkr_config_real_gate.py`, `uv.lock` and `pyproject.toml`, to the
audited H1 commit: all 41 files match byte-for-byte. The PaperCoordinator source,
new refresh/close tests and contract document match new main byte-for-byte.
The existing locked Python environment has the same committed `uv.lock`; no
installation, download or lockfile change was needed. Python 3.12.16, pytest
9.2.0, Ruff 0.17.4 and protobuf 7.36.2 were used.

Actual integration verification on the combined worktree:

- Original `test_concurrent_close_waits_for_own_query_not_other_attachment` plus
  `test_coordination_refresh_close.py`: **13 passed**, 2 warnings, 0.54s.
- Direct PaperCoordinator regression: **692 passed**, 2 warnings, 50.01s.
  Files: `test_{transport_attachment_lifecycle,http_coordination,coordination,
  coordination_refresh_close,owner_session,owner_session_safety,
  durable_execution,pinned_execution,http_response_slots,http_response_snapshots}.py`.
- Pinned SDK/FakeSocket `verify_ibkr_config_real_gate.py`: **128 passed**, 2.70s.
- Pinned SDK/FakeSocket `verify_ibkr_config_readback.py`: **101 passed**, 2.25s.
- Direct H1 Wire/IO-ordering/Handshake/Activation/Scoped/lease/bootstrap/runtime
  regression: **291 passed**, 1 warning, 2.38s. Files:
  `test_ibkr_{wire,io_ordering,handshake,activation_gate,scoped_activation,
  runtime_lease,scoped_acquisition,bootstrap,runtime}.py`.
- Ruff lint and formatting passed (253 files); merge diff whitespace checks
  passed. No unrelated complete suite was rerun. Warnings concern existing NumPy
  timedelta and synthetic fork-from-threaded-process deprecations.

All test commands used `sandbox-exec`, an empty environment, Python `-I`,
disabled pytest plugin autoload, no pytest cache and no bytecode writes. The
runner checked OS socket and fictional-file denial before adding Python socket
audit denial, asserted that loaded H1 and coordinator sources came from this
worktree, and installed a 180-second watchdog. Local SDK 1052.1 fixtures use
FakeSocket; no real issuer, TWS, Broker, credentials or private Broker evidence
were accessed. Initial H1 verifier runs failed because the launcher omitted
`ALPHAFORGE_DENIED_CANARY` (31 and 67 tests passed before their respective setup
failure). Supplying the existing fictional denied-canary path resolved both;
no product code or assertions were changed. The outer execution sandbox initially
prevented Seatbelt startup; subsequent runs explicitly applied Seatbelt from the
permitted execution context. These setup failures are not product regressions.

Runner, OS profile, exact file hashes and complete fresh logs are retained outside
Git in `/private/tmp/alphaforge-pr61-core-integration`. The runner's `pytest`
mode accepts the selections above; its `tool` mode accepts the verifier path and
`--sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'`.
Use `ALPHAFORGE_DENIED_CANARY=/private/tmp/alphaforge-readback-denied-canary`
with the retained `offline.sb` and the existing locked Python environment.

This is developer integration verification, not independent acceptance of the
new merge commit. Independent targeted integration review remains required before
an update to PR #61 is authorized. Historical audit-pending entries are preserved;
the operator's prior acceptance applies to the previous audited candidates.
No push, PR creation/update, GitHub merge, auto-merge, history rewrite, execution
permission change, real connection/order or spending occurred. Only the local
feature-branch merge commit is authorized here.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## PaperCoordinator concurrent refresh/close contract remediation V1

Base/latest remote main verified before development:
`79e59dd1829e8fc4752aca71f6b56f539e63218e`.
Branch/worktree: `fix/paper-coordinator-refresh-close-v1` /
`/private/tmp/alphaforge-paper-refresh-close-v1`.
The operator authorized local implementation, synthetic verification, docs and
local commit only. Main, PR #61 and its audited H1 files, existing worktrees and
stashes are preserved. No push, PR creation, merge, real Broker operation,
credential/private-evidence access, paid service or spending occurred.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

Root cause: `_operation()` returned from a durably completed core refresh before
reacquiring W in `inspect()`. Writer close could acquire W in that gap and set
closed/not-ready, making the completed query's report INDETERMINATE. Another
same-core query could also replace the first operation's result before inspection.
The only production change retains the existing per-core reentrant W in public
`refresh()` through the existing report/error construction. Successful DONE and
its report now share W; actual writer close follows the snapshot if refresh wins.
HTTP ACTIVE-to-CLOSING admission still runs under M before waiting for W, and
only already selected inflight work may finish. No locks, global serialization,
report overrides, evidence synthesis, journal/recovery changes or authority are
introduced. `_operation()` and Stop-before-W control paths remain unchanged.

Actual before/after evidence (fictional inputs, OS network/credential denial):

| Case | Base observation | Corrected observation |
| --- | --- | --- |
| Original unchanged lifecycle test, isolated | 1 passed; one scheduling sample is not proof of correctness | Passed in focused and related regressions |
| Original auditor close-first harness, 3 repeats before production edit | 0 passed / 3 failed: action ACCEPTED, BROKER_CONFIRMED, two HTTP evidence records; report INDETERMINATE after close | Old forced schedule excluded by W; the same-boundary nonblocking W-probe tests below pass |
| Original auditor report-first harness | 3/3 passed, COMPLETED | 3/3 passed, COMPLETED |
| A: close competes at action/report gap, fake + HTTP | Both deterministically failed with INDETERMINATE | Both COMPLETED, snapshot before writer close |
| B/C: own close pending during query; other attachment closes | Other attachment closed independently; accepted report exposed the race in the initial run, passed in another schedule | Own close waits through snapshot; other close finishes; accepted evidence retained |
| D: writer close owns W before query | Passed: query blocked/failed closed, no new HTTP request | Same; no deadlock or new request |
| E: timeout/404 missing evidence while close pending | INDETERMINATE, UNCERTAIN, no known lifecycle, full reservation | Same; no promoted success, reopen remains conservative |
| DONE persistence failure while close pending | ERROR, no certified result, full reservation | Same; durable BROKER evidence survives reopen, Stop/fresh-account gates remain |
| Kill/revoke/owner/context during refresh | All four set Stop before W became available | Same; no additional SUBMIT or authority |
| Second same-core query at first report boundary | Deterministically overwrote first report with INDETERMINATE | First COMPLETED/ACCEPTED; second INDETERMINATE/UNCERTAIN |

Before changing production, the calibrated 11-test focused baseline was
**2 failed / 9 passed**, 0.66s. Test-authoring calibration corrected new fixture
assumptions: unknown evidence has lifecycle `None` (not an invented UNKNOWN
transition), and idempotent dispatch may return prior evidence while emitting
nothing. No pre-existing assertion was edited or relaxed. The original COMPLETED
assertion and test file are byte-identical to Base. A later complete 12-test
matrix against unchanged main/Base source yielded **3 failed / 9 passed**, 0.50s;
the added failure demonstrates same-core query/report state substitution.

Actual verification:

- Initial corrected focused run: **12 passed**, 3 warnings, 0.93s (11 new cases
  plus the original failing test).
- Directly affected regression: **692 passed**, 3 warnings, 58.01s, using the
  independent worktree's Python 3.12.16 environment synchronized from `uv.lock`.
  Selection: transport attachment lifecycle, HTTP coordination, coordination,
  new refresh/close tests, owner session, owner-session safety, durable execution,
  pinned execution, HTTP response slots and response snapshots. These exercise
  shared-core lock/ownership, Stop, persistence and recovery effects. The
  unrelated 6,188-test suite was not run.
- Original unchanged test via unchanged auditor harness: normal scheduling
  **200/200 passed** (5.160s); 1-microsecond switching **200/200 passed** (5.167s).
  Counts are read from harness JSON, not its always-zero process exit status.
  Stress supplements deterministic evidence and does not replace it.
- `uv sync --locked --offline` succeeded from the existing default cache without
  downloads. An initial isolated empty-cache attempt lacked matplotlib; this
  setup issue was resolved using existing cached packages, with no network.
- Final focused run with source assertion and process watchdog: **13 passed**,
  2 warnings, 0.52s (all 12 new cases plus the original assertion).
- `uv run --offline --no-sync ruff check .` and formatting check passed
  (249 files reported by Ruff); diff whitespace and documentation links passed.
  Warnings are existing exchange-calendars/NumPy timedelta deprecations.

The OS runner verified denial with a fictional file canary and loopback bind,
then installed Python socket audit denial; environment and pytest plugin loading
were isolated. Test artifacts/logs remain outside Git at
`/private/tmp/alphaforge-refresh-close-verification`. The final focused runner
also checks the imported source path and has a 120-second process watchdog.
See [the contract and reproduction notes](PAPER_COORDINATOR_REFRESH_CLOSE_V1.md)
for exact linearization points, lock ordering and original harness constraints.

Independent Astra High audit is ready to be requested after the local commit;
no audit approval is claimed. Remaining limitations: only exercised synthetic
interleavings are established; reports remain historical, not live permission;
real Broker state, cross-process timing and execution readiness are not proved.

## H1-RG-01 final monotonic sample — pre-fix reproduction (2026-11-14)

Verified clean `feature/ibkr-h1-config-real-gate-v1` in its existing worktree,
HEAD `96e79e5c42b6cb05804b4df3dba2b6892ee4c680`, direct parent
`6cd8d1c82d2cbf02ec76a8fa3cce48cced17d8fa`, and ancestry from base
`79e59dd1829e8fc4752aca71f6b56f539e63218e`. Both rejected commits and all prior
audit/progress entries are preserved. The previous remediation is rejected;
its successful fixed-clock tests did not cover expiry of the relation sample.

Located and inspected the auditor's original files in
`/private/tmp/alphaforge-rg01-independent`. Before modifying production code,
ran its unmodified `test_independent.py` with selection
`final_relation_sample or expired_last_sample`: **8 failed, 82 deselected**.
UTC elapsed was 9.999 s; monotonic samples were 9.999 s, 9.999 s, then 10 s
(or the construction variants 10 s + 1 ns / 10.1 s). All three construction
assertions observed one unauthorized socket construction. Connect observed one
unauthorized connect; hello/bootstrap/config each observed one unauthorized
seven-byte send; partial config observed one unauthorized continuation completing
frame 308. Receipts remained consumed and reports INCOMPLETE, but rejection was
too late. These are FakeSocket observations, not real network activity.

The original auditor assertions/scripts were not edited. Their hashes and the
fresh pre-fix log are saved outside Git in
`/private/tmp/alphaforge-rg01-final-remediation`. Runs use isolated pinned Python,
SDK 1052.1, fictional fixtures, Seatbelt network/credential-read denial and Python
socket audit denial. No real issuer, TWS, Broker/configuration/private account
access or orders are authorized. Paper Execution: NO-GO. Live Trading: NO-GO.

### Final relation-sample correction and verification

The sole production change is in `_ConfigBoundary._check_binding()` in
`config_readback.py`: retain the fresh final clock value as `final_now_ns`, call
the existing `approval._check(lease, final_now_ns)`, then use that exact value
in the UTC/monotonic elapsed comparison. The existing strict UTC check uses its
fresh `now` sample. The shared approval validator enforces integer monotonic
time and `issued_ns <= final_now_ns < expires_ns` with cleanup grace disabled.
It also rechecks consumed state, owner and lease. No duplicated expiry policy,
new deadline, widened 250 ms tolerance or later unvalidated relation sample is
introduced. The previously installed construction/connect/every-send guards all
reach this implementation unchanged, including hello, startApi, reqConfigProtoBuf
and each partial-write continuation. Authorization rejection still latches and
persists `handshake_approval_expired_or_clock` plus
`real_config_authorization_rejected` through the existing real-gate mechanism.

The original eight auditor assertions were run unchanged before and after:

| Counterexample | Rejected HEAD observation | Corrected observation |
| --- | --- | --- |
| Construction: final sample at expiry | 1 unauthorized construction | 0 constructions |
| Construction: expiry + 1 ns | 1 unauthorized construction | 0 constructions |
| Construction: expiry + 100 ms | 1 unauthorized construction | 0 constructions |
| Connect: final sample at expiry | connect calls 0 -> 1 | 0 -> 0 |
| Hello: final sample at expiry | send calls 0 -> 1 | 0 -> 0 |
| Bootstrap: final sample at expiry | send calls 3 -> 4 | 3 -> 3 |
| Config: final sample at expiry | send calls 5 -> 6 | 5 -> 5 |
| Partial config: final sample at expiry | send calls 6 -> 7; completed 308 | 6 -> 6; no completed 308 |

All eight initially failed and now pass. In syscall cases, construction and
earlier calls occurred while authorization was valid. Corrected partial config
retains the seven-byte prefix sent before expiry; no additional bytes are sent.
No claim is made that already authorized bytes can be recalled. The original
four UTC equality/forward/backward/divergence cases all still observe zero
construction/connect/hello/config requests. Consumed approvals remain consumed.

Added 11 deterministic repository regression cases: the same eight boundary
scenarios plus partial hello, partial bootstrap, and uncertain physical close
after final-sample rejection. They assert the exact three monotonic samples,
unchanged outbound call counters after invalidation, allowed earlier frame/prefix
counts, consumed/rejected state, persistent diagnostics, all-false authority,
no restoration/reuse/retry, and retained lease/fence when close is uncertain.
These tests supplement, not replace or weaken, the unchanged auditor originals.

Actual completed checks (no skips):

- Original independent eight-case selection: **8 failed before**, **8 passed
  after**; 82 other cases deselected in both runs.
- Entire unchanged auditor `test_original.py` + `test_independent.py`:
  **99 passed**, including the original four and the eight final-sample cases.
  These are developer reruns of auditor-authored tests, not a new audit verdict.
- `verify_ibkr_config_real_gate.py`: **128 passed** (117 existing + 11 new).
- `verify_ibkr_config_readback.py`: **101 passed**, including existing one-shot
  308/310 and H1-RB-01 evidence-loss protection.
- `verify_ibkr_wire.py`: **30 passed**; `--handshake-only`: **21 passed**.
- Direct synthetic Wire/IO-ordering/Handshake/Activation/Scoped/lease/bootstrap/
  runtime selection: **291 passed, 2 warnings** (existing NumPy timedelta and
  synthetic fork-from-threaded-process warnings). No unrelated full-suite rerun.
- Ruff check passed; format check passed for 251 files; `git diff --check` passed.
- SHA-256 verification of both original auditor test files, runner and reproduce
  script passed after rerun. No original assertion or script was modified.

The exact auditor reproduction command, run from its existing directory, was:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-real-gate-offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  ALPHAFORGE_DENIED_CANARY=/private/tmp/alphaforge-readback-denied-canary \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I run_tests.py \
  -q -s -p no:cacheprovider -c pytest.ini --confcutdir=. test_independent.py \
  -k 'final_relation_sample or expired_last_sample'
```

For all 99 auditor cases, replace the final selection with
`test_original.py test_independent.py` and omit `-k`. Pinned SDK verifier commands
use the same OS-denied environment and Python, with `tools/verify_ibkr_*.py
--sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'`,
from the feature worktree. Python 3.12.16, protobuf 7.36.2 and SDK pins are
unchanged. The direct selection was
`tests/test_ibkr_{wire,io_ordering,handshake,activation_gate,scoped_activation,runtime_lease,scoped_acquisition,bootstrap,runtime}.py`
under Seatbelt, using `uv run --offline --locked --no-sync pytest -q`,
`PYTHONPATH=src`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, the existing locked project
environment, and a writable temporary uv cache. No dependency was installed or
lockfile modified. Fresh logs and original-file hashes remain outside Git in
`/private/tmp/alphaforge-rg01-final-remediation`.

Only four files change: `src/alphaforge/ibkr/config_readback.py`,
`tests/test_ibkr_config_real_gate.py`, `docs/IBKR_H1_CONFIG_READBACK_V1.md`,
`docs/PROGRESS.md`. The issuer remains default-disabled (`_APPROVED_ISSUER=None`);
no executable permit, provenance/identity, Risk Engine/Kill Switch, Contract A/B,
Handshake/Snapshot permission, whitelist or private recovery change is included.
All reports retain funding_admitted=false, execution_authorized=false,
trading_authorized=false, authenticated=false and h1_admitted=false.

Limits remain: the final validated samples and the following syscall are not
atomic with clocks, external processes or the Broker. State can change after
sampling or during a blocking call. Earlier bytes cannot be recalled, and local
checks do not authenticate a Broker or establish hard real-time guarantees.
Independent targeted re-audit is ready but pending; no independent acceptance is
claimed. The authorized new local commit directly follows rejected `96e79e5`,
with exact HEAD in the handoff. No push, PR, merge, issuer activation, real TWS/
Broker/configuration/private evidence access or orders occurred.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## H1-RG-01 targeted remediation — pre-fix reproduction (2026-11-14)

Verified clean worktree `/private/tmp/alphaforge-ibkr-h1-config-real-gate-v1`,
branch `feature/ibkr-h1-config-real-gate-v1`, exact rejected HEAD
`6cd8d1c82d2cbf02ec76a8fa3cce48cced17d8fa`, and ancestry from base
`79e59dd1829e8fc4752aca71f6b56f539e63218e`. No production code was changed
before reproduction. The rejected commit and earlier audit history are retained.

Using the existing `real_run` fixture, pinned SDK 1052.1 and FakeSocket, an
initially valid ten-second approval was consumed normally. Immediately after
the final OS observation returned, UTC was changed with monotonic time fixed.
All four pre-fix zero-construction assertions failed: UTC at expiry, UTC one
second past expiry, UTC 300 ms before issuance, and UTC elapsed time 250.001 ms
ahead of monotonic time each produced **1 construction, 1 connect, 1 API hello,
0 config requests**. The receipt stayed consumed; later dispatch rejection
produced INCOMPLETE diagnostic results. This confirms rejection occurred too late.

Execution used isolated Python 3.12.16/protobuf 7.36.2, macOS Seatbelt network and
credential-read denial, and Python socket audit denial. All identities, OS
observations and evidence were fictional. The initial nested sandbox invocation
could not apply Seatbelt; the successful run used the authorized outer execution
path with Seatbelt still enforced. An initial pytest collection error was fixed
by explicitly limiting its root/config scope. Neither is counted as test success.
Temporary reproducer and logs are outside Git in `/private/tmp/alphaforge-h1-rg01`.

This is local remediation authorization only. No issuer activation, actual
Broker/configuration access, independent audit acceptance or Phase 2 approval
is inferred. Paper Execution: NO-GO. Live Trading: NO-GO.

### Completed local correction and verification (2026-11-14)

The real activation now binds the exact `_RealBoundary`, checks its terminal
state and receipt/scope/lease identities, and reuses the existing complete
`_check_binding()` at the end of `check_authorization()`. Thus the post-probe
socket guard samples both clocks afresh, checking strict UTC and monotonic
expiry (equality rejects), the existing <=250 ms elapsed-time consistency rule,
consumed approval, purpose, account/config/session/generation and owner/lease
scope. The tolerance never extends expiry. No new clock policy or second
authorization implementation was introduced. Failure latches `_failed` and
persists a fixed authorization rejection plus the specific safe clock code.
Restoring time cannot clear a failure or permit receipt/socket reuse.

Inspection and additional pre-fix FakeSocket reproduction also demonstrated
late connect, API hello, bootstrap, configuration and partial-write windows.
The existing transport now calls the activation guard immediately before
`socket.connect` and each `socket.send`, after timeout/evidence preparation.
The base activation hook adds no permissions and preserves legacy behavior;
only the distinct real config activation supplies the full extra validation.
The correction does not introduce a second transport or alter native whitelists.

Same original counterexamples before/after correction (monotonic held fixed):

| UTC change after final OS probes | Before: construct / connect / hello / config | After: construct / connect / hello / config |
| --- | --- | --- |
| Exactly ten-second expiry | 1 / 1 / 1 / 0 | 0 / 0 / 0 / 0 |
| One second beyond expiry | 1 / 1 / 1 / 0 | 0 / 0 / 0 / 0 |
| 300 ms before issuance | 1 / 1 / 1 / 0 | 0 / 0 / 0 / 0 |
| Elapsed disagreement +250.001 ms | 1 / 1 / 1 / 0 | 0 / 0 / 0 / 0 |

The unchanged external reproducer passed all **9** assertions after correction
(four original cases plus five late windows). Before correction the five late
cases emitted respectively: hello; hello; hello+271; hello+271+308; hello+271+308.
After correction they emitted respectively: no frames/no connect; no frames;
hello only; hello+271 only; hello+271 plus a seven-byte incomplete config prefix.
For those late injections socket construction occurred while authorization was
still valid; no further connect/send occurred after rejection. No claim of
zero previously authorized bytes is made. The original four final-guard failures
construct no socket at all. Consumed receipts remain consumed and results remain
INCOMPLETE with diagnostic evidence. No retry/rearming occurs.

Added **22** deterministic `test_h1_rg01_*` cases to the existing `real_run`
fixture suite: the four original counterexamples, issuance/expiry without skew
grace, monotonic expiry equality, negative divergence, valid/exact +/-250 ms,
post-probe generation/lease/consumed-state/receipt-identity/terminal failures,
all five late boundaries, and uncertain lease cleanup after failed time checking.
Tests assert no outbound calls after invalidation, persisted clock diagnostics,
no authority, unreusable approvals/socket attempts, and conservative retained
fences when cleanup cannot be proven. Existing one-shot 308/310, H1-RB-01,
real/test isolation, default issuer, persistence and cleanup tests are retained.

Actual verification, all synthetic tests under the same Seatbelt network and
credential-read denial with fictional data (SDK verifiers also deny Python
socket audit events):

| Check | Actual result |
| --- | --- |
| Original and late external counterexamples | 9 passed, 0 skipped |
| `verify_ibkr_config_real_gate.py` | 117 passed, 0 skipped (95 prior + 22 new) |
| `verify_ibkr_config_readback.py` | 101 passed, 0 skipped |
| `verify_ibkr_wire.py` | 30 passed |
| `verify_ibkr_wire.py --handshake-only` | 21 passed |
| `verify_ibkr_scoped.py` | 19 passed |
| `verify_ibkr_activation_gate.py` | 13 passed |
| `verify_ibkr_config_evidence.py` | 73 passed, 0 skipped |
| Direct affected pytest selection below | 311 passed, 53 explicit SDK skips, 2 warnings |
| `uv run --offline --locked --no-sync ruff check .` | Passed |
| `uv run --offline --locked --no-sync ruff format --check .` | Passed, 251 files |
| `git diff --check` | Passed |

The direct selection was `tests/test_ibkr_{wire,io_ordering,handshake,activation_gate,
scoped_activation,runtime_lease,scoped_acquisition,bootstrap,runtime,config_evidence}.py`
(shell brace expansion). SDK skips are not PASS; the opt-in config-evidence
verifier exercised those fixtures. The two warnings were existing NumPy timedelta
deprecation and the synthetic lease test's fork-from-threaded-process warning.
No unrelated 6,188-test full-suite rerun was performed.

SDK commands used the common prefix:

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-real-gate-offline.sb \
  /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  ALPHAFORGE_DENIED_CANARY=/private/tmp/alphaforge-readback-denied-canary \
  /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_config_real_gate.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

Substitute each listed verifier, retaining `--handshake-only` for Handshake.
The direct pytest run used `uv run --offline --locked --no-sync pytest -q` under
the same OS profile with `PYTHONPATH=src`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`,
`UV_PROJECT_ENVIRONMENT=/Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv` and
`UV_CACHE_DIR=/private/tmp/alphaforge-h1-rg01/uv-cache`. Existing environment reuse
avoids installation or spending. Python 3.12.16, protobuf 7.36.2; pytest 9.2.0
and Ruff 0.17.4 were checked against the unchanged committed `uv.lock`.
Lock SHA-256: `5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.
Logs/reproducer/profile/canary/generated evidence remain outside Git.

During verification the first full focused invocation lacked the required
fictional-canary environment variable; it was rerun with the variable supplied.
An initial new-test assertion incorrectly excluded the existing cleanup OS
observation; it was corrected without production changes. Late-boundary injector
development also needed an empty-trace guard before selecting actual writes.
Initial Ruff-via-uv attempts could not write the default cache; the writable
temporary cache resolved this. These intermediate failures are not counted as
successful verification; final results above are actual completed runs.

Changed files only: `src/alphaforge/ibkr/config_readback_gate.py`,
`src/alphaforge/ibkr/wire_transport.py`, `tests/test_ibkr_config_real_gate.py`,
`docs/IBKR_H1_CONFIG_READBACK_V1.md`, `docs/PROGRESS.md`. No dependency, SDK pin,
Risk Engine, Kill Switch, Contract A/B, native whitelist or permission change.
`_APPROVED_ISSUER` remains `None`; no real issuer was installed or activated.
All reports retain funding_admitted=false, execution_authorized=false,
trading_authorized=false, authenticated=false and h1_admitted=false.
Prior operator-reported independent PASS findings for unchanged boundaries and
their original scope remain historical evidence, not approval of this revision.

Remaining limitations: a check and an OS syscall are not cross-system atomic;
clocks or external state can change after sampling or during a blocking call.
Already sent bytes cannot be recalled. Filesystem/OS delays are not hard real
time. This fix guarantees rejection at the exercised local checkpoints, not
continuous protection from arbitrary future clock changes or Broker identity.
Actual process/host/Broker behavior was not exercised. Independent Astra High
targeted re-audit is ready but **pending**; no independent PASS is claimed.
The new commit is local, directly on the rejected parent, with exact HEAD in the
handoff. No push/PR/merge, actual configuration read/write, TWS connection,
credential/private account access or Paper/Live order occurred.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## Proposed real-capable H1 config gate and launcher V1 — local/offline only

Base: `79e59dd1829e8fc4752aca71f6b56f539e63218e`, verified against clean main and
freshly fetched origin/main before development (PR #60 merge).
Branch: `feature/ibkr-h1-config-real-gate-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-h1-config-real-gate-v1`.
Exact new local committed HEAD is supplied in the handoff. Main, other worktrees,
stashes and the b63957c/dae49de rejected/remediation history are preserved.
Local implementation/tests/docs/commit only; no push, PR or merge.

Inspected Activation Gate/IO, Handshake approval, exclusive lease, Scoped Acquisition,
Wire/Runtime/Collector/Callback Bridge, official SDK 1052.1 and PR #59/#60
configuration evidence/readback contracts before coding. PR #60's merged metadata
and body were read: its final security PASS is operator-reported and exclusively
covers the prior offline candidate. No original private Astra High audit report
was independently retrieved; that acceptance is not extended to this proposal.

Added config_readback_gate.py, tools/ibkr_config_once.py, focused fictional tests
and tools/verify_ibkr_config_real_gate.py. The dedicated purpose remains
config_readback_once. Public main is structurally default-closed:
_APPROVED_ISSUER is None and refuses before TTY, files, SDK staging, local process
probes or sockets. No argv/environment/approval phrase installs an issuer. A
separately reviewed deployment/code change and exact actual-readback authorization
are both future requirements; no real-capable path is operationally released.

The real handoff is an exact separate activation/approval type, sharing the
existing single-use receipt lifecycle but never the controlled constructor or
socket opener. Real/test approval paths reject each other. The real API accepts
no socket factory. The existing controlled_activation real-socket guard, original
Handshake/Snapshot types and their outbound permissions remain unchanged.
A protected exact-type seam reuses Handshake approval; the same ConfigBoundary
method/message/byte rules and readback capture/publication implementation are
shared. Readback's default offline scope encoding and SYNTHETIC behavior remain
unchanged. Shared fence UI accepts a cleanup/lease-specific message; old defaults
and behavior are preserved. No second transport/decoder/permission system/store,
financial ledger or trading integration was added.

The proposed operator_attested_h1_readback_v1 policy strictly validates flat,
versioned claims, exact loopback Paper endpoint, account/client, <=30s UTC
attestations, process/build/session generation, Read-Only ON, automatic binding
OFF, known history and exact SDK/server/reqId. It separates A operator claims,
B local OS observations, C SDK observations and D independent Broker facts.
Bounded ps/lsof metadata checks use fixed argument arrays and no Broker query;
all such outputs were replaced with fictional fixtures in tests. B does not prove
TWS build/signing, Paper login or account ownership. D remains NOT_ESTABLISHED.
The selected A/B read-only policy is proposed, not an approved exception to real
identity or financial/execution requirements.

Real scope adds complete preflight/local-observation/review hashes and runner
PID/uid to the original account/session/lease/request-byte/timing binding. The
final socket guard checks the installed issuer, owned canonical root/history,
unchanged exact intent/approval files, scope, consumed receipt, lease and expiry,
including after OS probes. The coded root permits only the current attempt;
unknown/prior entries block instead of being silently recovered or waived.
There is no automatic history rollover/rearming. Human review and probes remain
inside the approved <=10s budget; impractical operator timing requires a separate
design decision, not an extension. Connect <=2s and bounded join/cleanup remain.

The real classifier stays BROKER_OBSERVED / REAL_WIRE_UNAUTHENTICATED, never
SYNTHETIC. The unchanged configuration verifier retains INDETERMINATE/PROVENANCE
for a matching false observation, BLOCKED for enabled true, and UNKNOWN for missing
presence. Acquisition/cleanup/persistence completion is separate from authenticity.
H1-RB-01 capture loss, missing close, uncertain write and failed publication cannot
become success. Existing private file fsync/readback/quarantine conventions are
reused; existing records can be reverified read-only/nonblocking before socket
construction. Uncertain physical/reader/lease release retains the shared fence;
lease-release failure is not retried, even if a descriptor was already closed.
A physical close is not Broker cancellation or complete evidence. No atomic
SQLite/file/network transaction or accepted real recovery is claimed.

Developer verification (locked Python 3.12.16, protobuf 7.36.2, pinned SDK 1052.1):

- New real-gate code-path simulation: **95 passed**. Fixtures simulate a future
  reviewed issuer and replace only the real constructor with FakeSocket and OS
  metadata with fictional observations. They are not deployment/code acceptance
  or actual Broker provenance. Cases cover approval/replay/scope/purpose/session,
  wrong/unknown claims, root/history, post-probe expiry/revocation, native 308/310,
  false/true/absent fields, bad/duplicate/delayed responses, H1-RB-01, partial writes,
  forbidden SDK/raw bytes, native close, reader/lease uncertainty, file/fsync/
  publication failure and tampered/replaced grant records. Five authority fields
  remain false throughout.
- Full regression after the shared approval/publication reuse: **6188 passed,
  214 explicit SDK skips, 2528 warnings**, 172.49s. SDK skips are not PASS.
  Later local post-probe/journal hardening and the optional fence prompt were
  checked by final focused/direct regressions; no unrelated full-suite repeat.
- Original PR #60 pinned SDK/FakeSocket suite remains **101 passed**.
- Existing SDK regressions: Wire **30 passed**, Scoped Acquisition **19 passed**,
  memory Runtime **7 passed**, Handshake **21 passed**. Final directly affected
  regression: **360 passed, 220 explicit SDK skips, 2 warnings**, 2.47s.
- Isolated launcher with nonexistent fictional input paths returned BLOCKED with
  all five authority fields false, before accessing those paths or any socket.
- Ruff check/format check (251 files), diff whitespace and updated documentation
  links passed. Only the nine scoped source/tool/test/document files are included;
  vendor copies, fake journals, profiles, logs, canary and caches stay outside Git.
- Verification used OS network/credential-read denial and Python socket audit
  denial, including a fictional denied canary. No test used a real socket,
  contacted 127.0.0.1:7497 or probed an actual TWS process/listener. Private evidence
  in tests is newly generated fictional data outside Git. No .env/credentials or
  private Broker/account evidence was accessed.

See [the expanded readback contract](IBKR_H1_CONFIG_READBACK_V1.md) for exact gate,
launcher, A/B/C/D policy, clock/history, source and review requirements. Independent
Astra High code/security audit of this revision is **pending**. Actual Paper/TWS
identity/settings, host probe compatibility, trusted review/deployment binding,
operator timing, history/recovery and authentic current-session custody remain
external gates. Actual acquisition has NOT occurred; H1 is NOT admitted.
All reports retain funding_admitted=false, execution_authorized=false,
trading_authorized=false, authenticated=false and h1_admitted=false. Contract A/B,
Risk, Kill Switch, idempotency, financial admission and Fake-only order execution
are unchanged. D2/D4, liabilities/fees, external orders, ownership and real recovery
remain unresolved. V1.0 per-order human approval and optional automation/version TBD
remain unchanged. **Paper Execution: NO-GO. Live Trading: NO-GO.**

## H1-RB-01 — targeted evidence-loss remediation

Base: `a86f58d694420374b030024dc1946ba0a22c9711`.
Rejected parent: `b63957ca863f01c2cdad672ecbaeec8b3ec16e55`.
Branch/worktree remain `feature/ibkr-h1-config-readback-once-v1` /
`/private/tmp/alphaforge-ibkr-h1-config-readback-once-v1`.
A new local remediation commit preserves the rejected candidate and audit history;
exact new HEAD is supplied in the handoff. No rebase/reset/history rewrite, push,
PR or merge. Main, unrelated worktrees/stashes and private evidence are preserved.

The operator-reported independent MEDIUM finding H1-RB-01 was reproduced before
production changes using pinned SDK 1052.1 and the existing fictional FakeSocket:

- A, max_events=6 only: Bridge retained six captures and dropped native close,
  recording event_bound_evidence_loss. Adapter, raw cleanup, public output and
  reopened result.json incorrectly reported OBSERVED, acquisition_complete=true,
  native_close_seen=true and problems=[].
- B, record_bytes=256/total_bytes=400: first six callback sources occupied exactly
  400 bytes; close was retained with empty source and
  source_bound_or_unsupported_evidence_loss. The same persisted success survived.
  Initial reproduction kept the original harness timeout; an additional isolated
  recheck of the immutable rejected Git object confirmed the literal Limits
  default timeout too. The final regression uses Limits(record_bytes=256,
  total_bytes=400) without changing its timeout default.
- Repaired A/B: status=INCOMPLETE, acquisition_complete=false,
  native_close_seen=false, observation=UNKNOWN. Both retain the exact Bridge loss
  code in adapter/raw/result diagnostics. Physical closure, reader stop and lease
  release remain true. Configuration consistency alone remains
  CONSISTENT_UNVERIFIED and cannot override missing acquisition/close evidence.

Changes are limited to config_readback.py, its focused tests, the
[readback contract](IBKR_H1_CONFIG_READBACK_V1.md) and this progress entry.
No shared Bridge, Wire, SDK, transport, approval, lease or execution code changed.
The adapter now checks Bridge observations throughout receive/inspect/poll/final
publication, latches all relevant failures, verifies exact retained callback
append/provenance and frozen capture sequence, and accepts native close only from
actual intact retained evidence. Evidence restoration/repeated polling cannot
clear a failure. Expected financial reducer INCOMPLETE/unsupported ConfigResponse
is distinguished narrowly from evidence loss. Default bounds are unchanged.

Raw evidence preserves Bridge diagnostics and labels cleanup as a pre-publication
candidate. Existing PrivateEvidence writes are followed by owned-file byte/mode
readback verification; final reports are refreshed and checked across publication.
Persistence failure latches failure and returns no success. A failed publication's
result.json, if present, is preserved as result.unacknowledged.json, never accepted
as a final result. No overwrite, new store, Broker/file atomicity claim or automatic
retry is introduced. Quarantine failure is a fixed recovery STOP diagnostic.

Actual verification under OS network/credential-access denial and pinned sources:

- Original A/B pre-fix reproduction: 2 passed (asserting the rejected successes),
  0.53s; exact-default Limits/rejected-object recheck: 2 passed, 0.10s.
- Original A/B after correction: 2 passed (asserting persisted failures), 0.11s.
- Final SDK/FakeSocket focused suite: **101 passed** (previous 86 cases plus
  15 targeted regression cases). Python socket audit denial remains active; only
  the existing fictional canary tests OS file denial, never credential reads.
- Directly affected readback/Bridge/Wire/Runtime/Handshake/lease/config-evidence
  unit regression: **275 passed, 152 explicit SDK skips, 2 warnings**, 1.81s.
  Skips are not compatibility PASS. Actual pinned SDK Wire cleanup regression:
  **30 passed**, 2.471s.
- Ruff check, formatting check (247 files), diff whitespace and documentation
  link checks passed. The unrelated 6,162-test full suite was deliberately not repeated:
  no shared boundary implementation changed in this targeted remediation.

The reported previous independent PASS areas (purpose isolation, one request,
308/310 compatibility, Handshake/Snapshot separation, replay/reconnect protection,
privacy and authorization isolation) remain unchanged; developer regressions do
not substitute for independent acceptance. **Astra High targeted re-audit pending**.
All reports retain funding_admitted=false, execution_authorized=false,
trading_authorized=false, authenticated=false and h1_admitted=false. Real acquisition
remains disabled/unapproved. Current Paper identity and actual H1 configuration,
D2/D4, liabilities/fees, ownership and real recovery remain unresolved. Risk,
Kill Switch, idempotency, Contract A/B and existing funding semantics are unchanged.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## H1 single-use configuration readback V1 — offline only

Base: `a86f58d694420374b030024dc1946ba0a22c9711`, verified against clean main and
freshly fetched origin/main before development. Branch:
`feature/ibkr-h1-config-readback-once-v1`. Worktree:
`/private/tmp/alphaforge-ibkr-h1-config-readback-once-v1`.
Exact local committed HEAD is supplied in the handoff. Main, other worktrees,
stashes and prior audited history are preserved. Local commit only; no push,
PR, merge, TWS connection, Broker request, settings change or order.

Added [the single-use readback contract](IBKR_H1_CONFIG_READBACK_V1.md),
[config_readback.py](../src/alphaforge/ibkr/config_readback.py), focused fictional
tests and an opt-in pinned SDK verifier. Inspected and reused Activation Gate/IO,
Handshake receipt, exclusive lease, Scoped Acquisition conventions, Collector,
Runtime, Wire/FramedConnection, Callback Bridge, SDK staging and PR #59's
unchanged config_evidence verifier. No second transport, SDK decoder, collector,
financial ledger or permission framework was introduced.

The distinct `config_readback_once` purpose requires a controlled test factory
at construction and socket creation. Production activation remains disabled;
there is no real configuration launcher. Its subclass-only SDK profile permits
one startApi and one exact reqConfigProtoBuf, plus physical close. The shared
SDK profile seam leaves existing Handshake/Snapshot/default request dictionaries
and launchers unchanged. Actual pinned SDK 1052.1 verification confirms
OUT.REQ_CONFIG=108 / wire 308, IN.CONFIG_RESPONSE=110 / wire 310, optional reqId
encoding and server support 219–226. One exact expected negotiated version is
approved; mismatch rejects before config dispatch. No Classic fallback, write,
account/order/market query, automatic retry or reconnect is permitted.

Versioned bounded scope binds attempt/approval identity, endpoint/account/client,
owner/lease, TWS instance/build, session/generation/configuration version, SDK
pins, reqId/full request-byte hash, expiry and private evidence directory.
Durable intent/approval precede fake socket creation. Existing receipt consumption
is one-shot even on rejected/malformed scope. Full acquisition/review budget is
<=10s, connect <=2s; expiry equality and UTC/monotonic divergence reject. Existing
private exclusive files retain raw original callback/payload provenance and
cleanup state. Failed physical close or unresolved reader retains lease and the
shared retained-run fence. No atomic file/network transaction is claimed.

Explicit present false may yield a complete CONSISTENT_UNVERIFIED synthetic
observation; true is a complete negative observation with BLOCKED validation.
Missing Boolean presence remains UNKNOWN. Wrong/duplicate reqId, unsolicited,
partial, duplicate/conflicting, malformed, tampered or unknown-field responses,
stale scope, wrong owner/generation/lease and uncertain shutdown fail closed.
The Collector's financial snapshot semantics remain unchanged: configuration
capture uses its existing Bridge after the handshake prefix, without financial
projection. Every output retains funding_admitted=false, execution_authorized=false,
trading_authorized=false, authenticated=false and h1_admitted=false. No M1 permit
or authentic human/Broker approval proof is produced.

Actual verification in the locked Python 3.12.16 / protobuf 7.36.2 environment:

- Final opt-in SDK/FakeSocket readback suite: **86 passed** (1.90s), including
  exact 308/310 native bytes, optional presence, supported/unsupported versions,
  bad/duplicate responses, original-source tampering, cross-purpose approval,
  scope/time/reuse mutations, partial writes, no response, clock/generation/lease
  changes, failed closure, unresolved worker, durable-write denial and no authority.
- Existing pinned SDK regressions: Wire **30 passed**; Handshake via Wire's
  `--handshake-only` entry **21 passed**; Scoped Acquisition **19 passed**;
  memory Runtime **7 passed**; PR #59 config evidence **73 passed**.
- Full regression after the shared boundary changes: **6162 passed, 132 SDK skips,
  2528 warnings**, 171.87s. SDK skips are not PASS; actual SDK checks ran separately.
  The final five malformed-scope/current-generation-close regression cases and
  their local safeguards were then verified by the 86-case SDK run and affected
  boundary suite: **224 passed, 137 SDK skips, 2 warnings**, 2.60s. No unrelated
  full-suite repeat was needed for those local changes.
- All test runs above used macOS `sandbox-exec` denying network and private
  credential roots; the focused verifier also denied Python socket audit events.
  A fictional denied file canary tested OS file denial without reading credentials.
- Ruff check and format check passed (247 files); documentation links, request
  descriptor pin and diff whitespace checks passed. Only source, tests, verifier
  and the two documents are included; SDK copies, synthetic evidence, profiles,
  canary, caches and credentials remain outside the Git diff.

Offline implementation and developer verification are complete; independent
Astra High code/security audit is **pending**, with no audit acceptance claimed.
Real acquisition requires separate design/audit/operator authorization and current
Paper/TWS identity, owner/lease, SDK/configuration, timing/provenance and recovery
proof. Actual H1 has not been observed; current Paper identity is not independently
established. Financial trust remains PROPOSED / NOT ACCEPTED; D2/D4, liability/fee
completeness, external orders, ownership and real recovery remain unresolved.
Contract A/B, IBKR funding admission, M1 exposure, Risk, Kill Switch, idempotency
and Fake-only execution protections are unchanged. V1.0 remains explicit per-order
human approval; automation is only an optional future enhancement, version and
timeline TBD. **Paper Execution: NO-GO. Live Trading: NO-GO.**

## Offline H1 TWS configuration evidence compatibility V1

Base: `5446ac81c22674da02d63de13f475c5208b1c5e0`, verified against clean main and
freshly fetched origin/main before development. Branch:
`feature/ibkr-h1-config-evidence-offline-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-h1-config-evidence-offline-v1`.
Exact local committed HEAD is supplied in the handoff. Main, existing worktrees,
stashes and audited history are preserved; no push, PR creation or merge.

Before coding inspected Scoped Acquisition/remediation, Wire/SDK boundaries,
Callback Bridge/source grammar, bootstrap schema checks, pinned SDK 1052.1,
Supervised ADR H1 and M1 ConfigurationClaim. ConfigResponse is a Protobuf-only
callback, with no Classic pair. The existing Bridge can retain its bytes but
marks the observation unsupported/INCOMPLETE; this milestone leaves that behavior
and every production outbound allowlist unchanged.

Added [config_evidence.py](../src/alphaforge/ibkr/config_evidence.py) and
[the compatibility contract](IBKR_H1_CONFIG_EVIDENCE_OFFLINE_V1.md).
`configuration_schema` resolves the actual generated EWrapper annotation and
checks exact three-file descriptor fingerprints, SDK 1052.1 and schema version 1.
`configuration_source_sha256` binds original payload/capture content and metadata.
`assess_configuration_evidence` reuses M1 ConfigurationClaim, IBKR Binding/
Provenance, Bridge Capture/ProtobufEvidence/source decoder, graph validation and
canonical hashing, without a second SDK decoder, collector, reducer or transport.

The required path is ConfigResponse.api.settings.
maintainAndResubmitOrdersOnReconnect: explicit reqId/api/settings/field31 presence
and a Boolean are required. Absent getter false is never accepted as disabled.
False may be CONSISTENT_UNVERIFIED; true BLOCKS; missing is INDETERMINATE; wrong
session/generation/request, stale/revoked/restarted/reconnected/changed claims,
unsupported SDK/server and duplicate/contradictory responses deny. Supported
claimed server range is 219..226. Source payload must match both frozen callback
bytes and deterministic known-field reserialization, rejecting duplicate scalar
encodings, unknown fields and noncanonical forms without implementing a Protobuf
parser. Exact canonical-form requirements may reject real TWS output; no actual
runtime compatibility is claimed.

All output reports permanently retain funding_admitted=false,
execution_authorized=false, trading_authorized=false, authenticated=false and
h1_admitted=false. Boolean conversion rejects and public JSON is redacted.
The report cannot directly substitute for an M1 ConfigurationClaim or a permit.
Only synthetic provenance can reach local consistency; Broker source labels,
request-ID equality and matching hashes do not authenticate current TWS, Paper
account, operator or physical acquisition. Coherent fabricated source/metadata and
omitted external activity remain outside this validator's guarantees.

Actual final verification, existing Python 3.12.16/protobuf 7.36.2 environment,
unchanged committed uv.lock, no installation:

- Opt-in [pinned SDK verifier](../tools/verify_ibkr_config_evidence.py):
  **73 passed**, 0.14s. Existing sdk_source.stage_sdk checked all 235 official
  source hashes, setup pin, runtime versions and staged imports. Tests used the
  actual official decoder, generated optional fields, unchanged Bridge wrapper,
  existing FakeSocket, official SDK framing reader and existing Wire message
  extractor. EClient/real Wire were never constructed; FakeSocket received no
  outbound bytes or connection attempt. OS deny-all-network plus Python socket
  audit denial were active. No source or setting was modified in TWS/SDK.
- Focused ordinary pytest: **20 passed, 53 skipped**, 1 dependency deprecation
  warning, 0.58s. These skips are explicitly opt-in SDK preconditions; all 53
  native cases actually ran in the 73-test SDK command above, not inferred PASS.
- Affected regressions: **2637 passed, 53 skipped**, 60 dependency deprecation
  warnings, 45.68s. Command: `pytest -q tests/test_ibkr*.py tests/test_financial*.py
  tests/test_paper_spending_cap.py tests/test_fake_execution.py
  tests/test_durable_execution.py tests/test_owner_session.py
  tests/test_owner_session_safety.py tests/test_reconciliation.py
  tests/test_readiness.py`, using `PYTHONPATH=src`, existing project environment
  and `uv run --offline --locked --no-sync`. The same 53 native opt-in cases were
  covered separately under the verified SDK.
- Negative cases cover explicit true/absent fields, Boolean/DTO corruption,
  optional presence, malformed/noncanonical payloads, schema fingerprint/type,
  source bounds/hash mismatch, versions, request/session/owner/generation binding,
  lifecycle invalidation, stale/revoked/future evidence and duplicate responses.
  Network, clock, I/O and actual SDK request/write/order/send methods are trapped
  during pure evaluation; result-to-permit/M1 conversion is rejected.
- `ruff check .`: passed; `ruff format --check .`: 243 files already formatted;
  `git diff --check`, relative links and exact five-file scope passed. No shared
  code changed; unrelated full suites and earlier real-runtime verifiers were
  not rerun. There is no claim of independent Astra acceptance.

The prior funding/execution evaluators, M1, Scoped Acquisition, Wire, Bridge,
SDK boundaries, Risk, Kill Switch, idempotency, Contract A/B and launchers remain
unchanged. reqConfigProtoBuf is not added to any outbound allowlist;
updateConfigProtoBuf/configuration writes and Read-Only changes remain forbidden.
No Broker connection, query, order, account/private evidence, credentials or .env
access. No new execution authority or financial readiness flag exists.

Current-session H1 remains unresolved. A future separately authorized read-only
TWS query (GET-only intent, not HTTP) requires independent code/acquisition audit,
current Paper/account/TWS/configuration/ownership authentication, one bounded
correlated request, preserved original physical bytes and timing, duplicate/error
handling, currentness/revocation and disconnect/fencing. It must preserve Read-Only
and no-write/no-order constraints and cannot infer funding from a disabled setting.
D2/D4, fees, liabilities, external orders and real recovery remain unresolved.
Ready for independent Astra High offline compatibility audit only.
Paper Execution and Live Trading remain **NO-GO**.

## M1-SEC-01 approval expiry binding targeted remediation

Base: `45eb6de45b6a4ef7aab38e44f15d9d12c25d0ac6`.
Rejected candidate and parent: `e1314c0a4edf473d79173ca64507a65e2234d0a0`.
Branch: `feature/ibkr-supervised-exposure-policy-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-supervised-exposure-policy-v1`.
Verified exact clean rejected HEAD before production edits. A new local commit
preserves that candidate and audit history; final HEAD is supplied in the handoff.
The operator reports independent MEDIUM finding M1-SEC-01 and a LOW scope-wording
inconsistency. This entry records remediation/developer verification, not targeted
re-audit acceptance. No rebase, reset, push, PR creation or merge.

Before changing production code, reproduced the exact counterexample using the
existing fictional pytest fixture through runpy, explicit NOW and no Broker I/O:

| Same synthetic claim evaluated at NOW + 11 seconds | Rejected candidate | Remediated |
| --- | --- | --- |
| Original approval expires at NOW + 10 seconds | BLOCKED | BLOCKED |
| Modify only expires_at to NOW + 19 seconds, retain original digest | CONSISTENT_UNVERIFIED | BLOCKED (approval binding_mismatch) |

All three funding/execution/trading authorization flags remained false even in
the rejected consistency result; this does not diminish the content-binding flaw.

`approval_content_sha256(context, policy, approval)` now uses canonical approval
content format v2 with a distinct domain/version. It binds the complete existing
context/policy plus ApprovalClaim schema_version, approval_id, original
evaluated_at, approved_at and expires_at. The content_sha256 field itself is
excluded, preventing circular hashing; a well-formed placeholder is allowed for
pure digest calculation, never as an approval issuer. Existing graph/type/size
checks and canonical encoding remain in use. Approval timestamps must be aware
UTC; added offset tests exposed shared timestamp normalization, so this check is
local to the new binding entry point, without changing shared validation.

The evaluator recomputes that complete binding only when an approval is supplied;
missing approval remains INDETERMINATE. All time-order/lifetime/currentness,
expiry equality, supplied consumed-state and context mutation checks remain in
force. Old context-only digests reject. A newly computed digest can support only
CONSISTENT_UNVERIFIED supplied claims; it proves neither genuine human approval
nor currentness/authenticity and grants no execution authority.

Corrected the ADR's LOW wording issue: its original documentation-only scope is
historical, distinct from the subsequently authorized offline M1 implementation.
Overall financial trust-model status remains PROPOSED / NOT ACCEPTED. D2/D4 and
real identity/configuration/fees/ownership/recovery gates remain unresolved.
Updated the canonical-binding paragraph only; no funding contract was relaxed.

Actual final verification, existing Python 3.12.16 environment, committed uv.lock,
`uv run --offline --locked --no-sync`, `PYTHONPATH=src`, no installation:

- Focused `pytest -q tests/test_ibkr_supervised_exposure.py`: **200 passed**,
  1 dependency deprecation warning, 1.04s. Includes original counterexample,
  each approval identity/time mutation, legacy digest rejection, deterministic
  non-circular hashing, malformed/non-UTC times, unsupported version and invalid
  ordering, plus all previous arithmetic/H1/Risk/reuse/isolation cases.
- Same affected regression command documented in the original M1 milestone:
  **2714 passed**, 60 dependency deprecation warnings, 44.25s (includes focused).
- `ruff check .`: passed; `ruff format --check .`: 239 files already formatted;
  `git diff --check`: passed. Relative links and exact four-file scope checked.
- Compared evaluator bodies against the rejected parent: unchanged except moving
  the digest calculation into the supplied-approval branch and passing ApprovalClaim.
  Records, exposure arithmetic, H1, Risk integration, existing expiry/reuse rules
  and result isolation remain unchanged. No shared code changed; unrelated full
  suite and SDK/runtime verification were not rerun.

Every result retains funding_admitted=false, execution_authorized=false and
trading_authorized=false. No real approval issuer, durable consumer, permit,
transport or handoff. Contract A/B, existing funding evaluator, Risk, Kill Switch,
idempotency and Fake-only protections are unchanged. Coherently forged or rolled
back caller claims/time remain outside this pure consistency check's guarantees.
No TWS connection, Broker request, account access, credentials/.env/private evidence
or order. Ready for independent Astra High M1-SEC-01 targeted re-audit only;
Paper Execution and Live Trading remain **NO-GO**.

## M1 offline supervised exposure policy and approval binding V1

Base: `45eb6de45b6a4ef7aab38e44f15d9d12c25d0ac6`, verified against clean local
main and freshly fetched origin/main before implementation. PR #57 post-merge
push [CI 43556869954](https://github.com/liltonyli/AlphaForge/actions/runs/43556869954)
was completed/success on that exact SHA. The connected GitHub generic read-only
API established this after the local gh CLI proved unavailable; no credentials
were inspected. Branch: `feature/ibkr-supervised-exposure-policy-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-supervised-exposure-policy-v1`.
Exact local HEAD is supplied after the commit in the handoff. Main, stashes and
all earlier worktrees/history are preserved; no push, PR creation or merge.

The operator reports M1 offline implementation design acceptance GO in the latest
Astra High entry-gate review and explicitly authorizes this local offline coding
task. Clarified only those gates in the
[supervised ADR](ADR_IBKR_SUPERVISED_PAPER_EXPOSURE_V1.md). Overall financial
trust-model status remains PROPOSED / NOT ACCEPTED, with D2/D4 unresolved; runtime
implementation, persistent handoff, executable permits and orders are not
authorized. No independent recovery of the entry-gate report is claimed.

Added [supervised_exposure.py](../src/alphaforge/ibkr/supervised_exposure.py),
containing pure, deterministic `evaluate_supervised_exposure(context, policy,
approval, history, evaluated_at=...)` and `approval_content_sha256(context,
policy)`. Records are frozen/private-repr and revalidated at every public entry:
ExposurePolicy, ExposureContext, RoundClaim, CurrentClaims, ConfigurationClaim,
FeeCommitment, ApprovalClaim, HistoryClaim and UsedClaim. Reused existing
IBKR Binding/Provenance/NativeContract/Candidate/Quotation, OrderIntent,
PaperLimits, SessionWindow, exact Decimal bounds/context, financial graph
validation/outcome vocabulary, content hashing and risk.check_projection.
No shared implementation or existing financial/execution contract was modified.

The local expression is P + F + R_exit <= B, with a positive cent-denominated
budget at most USD 2,000 and existing stricter Risk checks. Principal is retained
at least at the original one-share BUY limit reservation. Twelve unique
side/category fee claims cover the six existing categories for BUY and SELL.
Each component is rounded upward to cents; F contains observed fees and BUY
unresolved reserves, while R_exit contains only unresolved SELL reserves. The
candidate's full fee budget must equal its corresponding side's reserved total,
preventing a larger allowance from being omitted. Explicit history floors cannot
be reduced; observed fees cannot release a prior unresolved fee reserve. Duplicate
obligation IDs/categories reject. No sale-proceeds/cash input, reserve transfer,
booking, settlement, reservation release or round-state mutation exists.

The approval digest binds the actual context and policy: exact account/session/
client/owner/epoch/lease/database/revision; native contract/order/intent/key/round/
slot; budget/fees/Risk; evidence versions and original times; quotation, supplied
SessionWindow/cutoff; and configuration evidence including TWS instance/build/
endpoint, server/request/generation, verification time and configuration version.
Expiry is capped at 30 seconds and all earlier policy/evidence/freshness/session
bounds. The supported claim schema/evidence profile is version 1; H1 source claims
pin SDK 1052.1 and supported configuration server versions 219..226. Configuration
absent/true/conflicting/stale/restarted/reconnected/changed or mismatched rejects.
Consumed approval/intent/key and repeated round-slot claims reject against
explicit supplied history. SELL requires one resolved owned share, complete
commission claims and the prior BUY slot. No human approval issuer, durable
consumer or global replay/rollback authority is implemented.

Every result, including CONSISTENT_UNVERIFIED, permanently exposes
funding_admitted=false, execution_authorized=false, trading_authorized=false and
authenticated=false. Boolean conversion rejects; public JSON contains only fixed
redacted diagnostics. INVALID > BLOCKED > INDETERMINATE > CONSISTENT_UNVERIFIED
is claim-consistency precedence, never READY or funding admission. Non-synthetic
provenance labels remain INDETERMINATE; a caller cannot authenticate Broker facts
by changing a source label. No result is a OneTimePermit, FakePermit or financial
evidence record, and no consumer/adapter is added.

Actual final verification with existing Python 3.12.16, pytest 9.2.0, Ruff 0.17.4,
committed unchanged uv.lock and no dependency installation:

- Focused synthetic tests: **174 passed**, 1 dependency deprecation warning,
  1.00s. Tests cover one-share BUY/SELL, equality/excess, rounding/typed bounds,
  missing obligations, partial/unresolved activity, exact binding/mutation,
  expiry/reuse/rollback claims, duplicate/conflicting intent and slot history,
  H1 lifecycle/metadata, unsupported scope/Live, stricter Risk, no reserve release,
  no sale-proceeds capacity, result isolation and repeated deterministic calls.
- Affected regressions: **2688 passed**, 60 dependency deprecation warnings,
  44.43s, including the focused tests. Command: `pytest -q tests/test_ibkr*.py
  tests/test_financial*.py tests/test_paper_spending_cap.py tests/test_paper.py
  tests/test_fake_execution.py tests/test_durable_execution.py
  tests/test_owner_session.py tests/test_owner_session_safety.py
  tests/test_reconciliation.py tests/test_readiness.py`.
- Commands used `PYTHONPATH=src`, `uv run --offline --locked --no-sync`, explicit
  existing project environment and a temporary external uv cache. Focused traps
  reject network, SDK import, clocks, filesystem/SQLite I/O and execution seams;
  static inspection also rejects datetime clock and Broker calls.
- `ruff check .`: passed; `ruff format --check .`: 239 files already formatted;
  `git diff --check`: passed. No shared code changed, so the unrelated full suite
  and real SDK verifiers were not rerun. No runtime compatibility claim is made.

Remaining limitations: all history/monotone time/ownership/coverage inputs are
unverified caller claims. Coherent forged or rolled-back history/time cannot be
detected globally; a digest proves content equality only. The SessionWindow is
supplied, not authenticated exchange/session evidence. Actual Paper identity,
permissions, TWS configuration, D2/D4 liability/fee decisions, applicable fee
coverage, account-wide loss bounds and real reconciliation/recovery are unresolved.
Synthetic flags do not close those gates or authorize trading. Funding Decision
ADR, Contract A/B, IBKR funding semantics, Risk/Kill Switch, idempotency, Fake-only
boundaries, launchers, SDK/transport and financial ledgers remain unchanged.

Ready for independent Astra High code audit, not self-accepted. No Broker/TWS
connection or request, account/private evidence, credentials/.env access, permit
issuance, order or spending occurred. Research and development budgets remain
separate. Paper Execution and Live Trading remain **NO-GO**.

## Supervised Paper ADR H1/M1 targeted design remediation

Base: `00af9783b3a6e38da37cff98b56cc38d964d1d25`.
Rejected candidate and parent: `335b14f8df366a31a1d25882b36864a7f0181aef`.
Branch: `docs/ibkr-supervised-paper-exposure-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-supervised-paper-exposure-v1`.
Verified the exact clean candidate before edits; preserve it and audit history
with a new local documentation commit, whose HEAD is provided in the handoff.
No rebase, reset, push, PR or merge. The operator reports independent Astra High
H1 HIGH and M1 MEDIUM findings; this records targeted remediation and developer
verification, not independent re-audit acceptance or new approval.

H1 before: application-level no-retry did not cover TWS automatic resubmission.
After: [the proposed ADR](ADR_IBKR_SUPERVISED_PAPER_EXPOSURE_V1.md) specifies
`maintainAndResubmitOrdersOnReconnect` semantics, a current-instance/session/
account-bound explicit-present-false gate, original verification time and expiry,
STOP for missing/enabled/conflicting/stale/unverifiable evidence, and invalidation
on restart/reconnect/relevant configuration change. Disabling the setting does
not cancel accepted orders or establish Broker exactly-once behavior. Expired
approval never permits a second send; unknown order state requires reconciliation
and outstanding principal/fees/exit reservations remain conservatively retained.

Checked official IBKR ApiSettingsConfig and Setting Management references and
statically inspected SDK 1052.1. The existing 235-file source manifest and setup
hash pins matched. Generated descriptor inspection confirmed optional bool field
31 under ConfigResponse.api.settings, with absent getter false distinct from
explicit-present-false; reqConfigProtoBuf requires server >=219 in pinned source.
No SDK client import, request, connection or configuration update occurred.
Current permitted acquisition does not establish this property: real configuration
verification remains unresolved and execution-blocking, never assumed disabled.

M1 before: the first offline implementation PR had no closed acceptance boundary.
After: exactly **Offline Supervised Exposure Policy & Approval Binding V1**,
limited to pure deterministic local exposure evaluation, bounded versioned inputs,
exact approval-content binding, supplied-state expiry/reuse rejection, conservative
UNKNOWN, existing Decimal/Risk/types, synthetic negatives and non-authoritative
reports. All results retain execution_authorized=false and funding_admitted=false;
no executable permit or persistent handoff authority. Explicit exclusions cover
transport/SDK sending/placeOrder/cancelOrder, execution activation, durable
approval consumption, new ledger/state machine and weakening existing contracts
or Fake-only/Risk/Kill Switch/idempotency. Added testable offline acceptance
criteria; actual financial D2/D4 decisions, TWS configuration evidence, applicable
fees, ownership and real recovery remain separate gates.

Verification: reviewed the full two-file documentation diff and source citations;
relative links, required H1/M1 clauses, Markdown/whitespace and git diff --check
passed. Existing trust-boundary, D1-D5, exposure accounting, approval binding and
original absolute STOP clauses were preserved; H1 adds another STOP condition.
Funding Decision ADR, Contract A/B, source, tests, configuration and lockfile are
unchanged. No implementation tests or Ruff rerun for Markdown-only remediation;
static SDK/schema checks do not validate actual TWS behavior or configuration.
No credentials, .env, private Broker evidence, account access or order execution.
Ready for independent Astra High targeted H1/M1 re-audit only. Implementation,
Paper Execution and Live Trading remain **NO-GO**.

## Proposed supervised IBKR Paper local exposure ADR

Verified fetched `origin/main` and development Base:
`00af9783b3a6e38da37cff98b56cc38d964d1d25` (merged Funding Decision PR #56).
Branch: `docs/ibkr-supervised-paper-exposure-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-supervised-paper-exposure-v1`.
Exact local commit HEAD is provided in the final handoff, avoiding a
self-referential hash in this record. Main, existing worktrees and stashes were
not modified; no push, PR creation or merge was performed.

Created [the proposed exposure ADR](ADR_IBKR_SUPERVISED_PAPER_EXPOSURE_V1.md),
status **PROPOSED — NOT ACCEPTED — EXECUTION NO-GO**, semantics
`ibkr_supervised_paper_exposure_v1`. The operator reports prior Astra High design
feasibility CONDITIONAL and possible defensibility of a supervised local-order
commitment model; account-wide loss, complete liabilities and final fees cannot
currently be bounded. These are operator-provided review findings. The original
design report was not independently recovered or verified; original-report
wording, revision and approval scope remain INDETERMINATE. No report path or new
independent acceptance is claimed.

The proposed envelope is one operator/Mac/fixed Paper account/process/canonical
SQLite database and one supervised round: at most one one-share BUY, followed
by at most one separately approved one-share SELL with resolved BUY evidence and
supported ownership. Verified initial clean holdings/orders, native contracts,
Limit/DAY/RTH, existing Risk limits, Kill Switch and durable idempotency remain
required. No leverage, shorting, bracket/OCA, modifications, autonomous retries,
resubmission or unattended execution. Automated trading remains an optional
future enhancement with version, schedule and scope undecided; V1.0 has no
unattended-capability dependency.

The candidate `P + F + R_exit <= B` constrains local simulated commitments only;
USD 2,000 or lower is indicative, not available cash or spending authorization.
Documented one-shot approval bindings and proposed 30-second expiry, principal
and unresolved fee retention, no sale-proceeds replenishment, partial-fill/fee/
correction/restart STOP behavior and non-atomic SQLite/network send windows.
Existing native persistence is not a reservation owner, financial ledger or real
execution recovery implementation; reuse requires separately approved integration.

The Funding Decision ADR is unchanged. D1-D5 explicitly identify proposed changes
in bound meaning, treatment of background account-wide unknowns, nonzero local
reservations/round, fee-reserve meaning and operational exclusivity assumptions.
None is accepted: existing liability/fee STOP conditions and Contract A/B/IBKR
simulated-budget semantics remain in force. Unknown applicable fee coverage or
required financial evidence, identity/permissions, external orders, ownership,
uncertain sends, duplicate risk, missing/conflicting executions/commissions,
unsupported corrections, recovery gaps, Kill Switch or expired/reused approval
remain absolute STOP conditions. No unknown becomes zero and no approval or
consistency report becomes execution authority.

Documentation validation: reviewed the full two-file diff, confirmed relative
links and required envelope/approval/STOP/gate sections, checked Markdown fences
and whitespace, and ran `git diff --check`. Verified exact Base, clean starting
worktree, preserved Funding Decision ADR and no source/test/configuration/lockfile
changes. No tests or Ruff rerun for this Markdown-only proposal; no claim of
runtime compatibility or trading safety validation. No Broker connection, account
access, credentials, .env or private evidence access occurred. Research and
development budgets remain separate; zero spending is authorized.

Ready for independent Astra High design review only. Design acceptance, a
specific offline implementation authorization, negative testing/code audit,
separately authorized session evidence, per-order execution consent and
end-to-end supervised accounting/recovery acceptance remain outstanding.
Implementation, Paper Execution and Live Trading remain **NO-GO**.

## IBKR Paper Funding Evidence Decision Gate ADR (2026-11-13)

Base: `df029263c249f0d26d4ee03ebbde929857581117`, verified against clean local
`main` and local `origin/main`; remote freshness was not checked.
Branch: `docs/ibkr-paper-funding-decision-gate`.
Worktree: `/private/tmp/alphaforge-ibkr-funding-decision-gate`.
Exact locally committed HEAD is supplied in the final delivery report rather
than embedded in its own commit.

Created [the decision-gate ADR](ADR_IBKR_PAPER_FUNDING_DECISION_GATE.md), recording
the **Operator-transcribed prior audit verdicts**: Paper identity feasibility
**CONDITIONAL**; liability completeness **NOT ESTABLISHED**; fee upper-bound
feasibility **NO-GO**; Paper-only simulated funding contract
**NOT DEFENSIBLE for positive execution admission**; Paper Execution **NO-GO**;
Live Trading **NO-GO**.
Separated official-source findings, existing implementation facts, reported audit
conclusions and unresolved assumptions. Documented statement/publication cutoffs,
unpublished liabilities/external orders, cash/buying-power/borrowing semantics,
Fixed/Tiered applicability and all-fill fee bounds, corrections/partial fills,
and current identity/permission authentication limits.

The full latest independent decision report was not supplied or found in tracked
documentation; the operator confirms that the final report was in a separate
Astra High Codex Thread, without a verified report file path or GitHub link.
The ADR labels the verdicts as operator-transcribed and does not claim to have
independently read or verified that report. Verification of original wording,
reviewed revision, evidence and approval scope, and any conclusion requiring
those missing details, is **INDETERMINATE**. The earlier Astra High financial
audit original is **not independently recoverable**.
Report provenance remains an external documentation-review follow-up; no new
independent acceptance is claimed. Public official pages were checked only to
support references, without repeating feasibility research or accessing an account.

Contract A/B and the current IBKR offline admission contract are unchanged. No
positive funding permit or authorization flag changes. The possible future
Paper-only bounded-risk architecture is an unapproved alternative requiring a
separate proposal, explicit approval and independent review. Unknown identity,
incomplete liabilities, unbounded applicable fees, unresolved external orders,
stale evidence, uncertain ownership or incomplete recovery cannot authorize
execution. Phase 1 scope and separate research/development budgets are unchanged;
zero spending remains authorized.

The operator's product scope correction supersedes the continuous-automation
wording recorded in documentation commit
`b798f05afd42869aac6e540493bedbc448bda3a4`. The single-user, single-Mac,
restricted-strategy IBKR Paper product now has this roadmap:

- V1.0: Strategy signal → Risk assessment → Prepared order → Explicit per-order
  operator approval → IBKR Paper execution → Fills/fees →
  Persistence/reconciliation/recovery.
- Optional Future Enhancement — version TBD: Bounded, pre-authorized automated
  Paper execution is only an upgrade possibility, requiring separate design and
  safety acceptance, including risk limits, authorization expiry,
  Kill Switch, idempotency and anomaly shutdown.
- Live Trading: Separately gated and **NO-GO**.

The operator clarified after local commit
`0a1db3a33e294c55af61514ed2d34767680921ef` that automated trading is not committed
for any specific release; its version, schedule and scope remain undecided.
V1.0 must not depend on developing unattended trading capabilities.

V1.0 excludes unattended order scheduling, long-lived automatic execution permits,
automatic rearming and autonomous order resubmission. Per-order approval cannot
replace missing financial evidence or promote `CONSISTENT_UNVERIFIED` into
execution permission. Paper account identity, funding evidence, Kill Switch,
durable idempotency, uncertain-response isolation and recovery remain required.
No implementation, standing authorization or trading approval is granted.

Documentation verification: reviewed the full two-file diff and contract/source
references; `git diff --check` passed. A local documentation check verified
relative file links, required verdict/STOP text, balanced code fences, whitespace
and the exact two-file scope. Source/tests/configuration/lockfile are unchanged;
unit tests and Ruff were not rerun for this Markdown-only change. No installation,
Broker interaction, credential/private-evidence access, push, PR or merge was
performed. Ready for documentation review with the report provenance gap stated;
Paper Execution and Live Trading remain **NO-GO**.

## Native persistence F2/F3 targeted remediation (2026-11-13)

Original Base: `8ab6f60577ebaf41048c218fea7432c5385781fe`.
Rejected parent: `3a8223eb167ddc7399981686740d070abb5f117a`, preserved in history
on the same `feature/ibkr-native-evidence-persistence-v1` branch and designated
worktree. Verified exact clean HEAD before production edits. Main remains at Base;
no fetch, rebase, reset or unrelated branch/worktree/stash changes. The operator
reports independent F1 acceptance and new F2/F3 MEDIUM findings; this entry records
developer verification, not new independent acceptance. Exact new HEAD is reported
after the local commit.

Before changing repository production or test files, independently reproduced all
three findings on the rejected HEAD using a temporary script, pinned SDK 1052.1,
fictional FakeSocket ingress, isolated Python and macOS OS deny-all-network.
Retained only the three newly created fictional journals under
`/private/tmp/alphaforge-f23-synthetic-o0gddrgz`; no historical Broker evidence was
accessed. Repeated the current verifier against a temporary export of the exact
rejected tracked source; F2 also reproduced in a Protobuf/Classic paired callback.

| Independent counterexample | Rejected append/reopen | Remediated append/reopen | Old journal reopen |
| --- | --- | --- | --- |
| Duplicate conflicting acctNumber members | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED unchanged |
| Encoded bool not-a-bool | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED unchanged |
| Raw filled=2147483647 with ordinary Decimal substitute | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED unchanged |

F2: added a complete bounded validation pass inside the existing source decoder,
before dictionary/namespace reconstruction. Tagged member pairs stay lists until
all names are checked unique, including equal duplicates and unprojected SDK
members. Enforces exact tags/arity, Boolean/None spelling, numeric/hex
representations, 256-bit ints, 262144 source bytes, 4096 nodes, depth 10, 512
members/items and bounded names. Bare JSON objects/numbers/constants cannot
trigger dictionary overwrite or scalar coercion. All callback and raw envelopes
must be the encoder's tuple(args tuple, kwargs dict), before argument binding or
empty-kwargs checks. Invalid data uses fixed source_encoding_invalid diagnostics
(and existing fixed Classic source diagnostics), retaining the original bytes.
Decimal E/e spelling is allowed for both legitimate encoder capitals contexts;
all other numeric representation/precision checks remain exact, with no source
rewrite. No new generic codec/serialization framework is introduced.

Adjacent cases tested: duplicate equal/contradictory members, duplicate dictionary
keys, Unicode-escaped duplicate names, ignored metadata, JSON Boolean-to-int
coercion, leading-zero/whitespace numeric spellings, extra scalar/enum/protobuf
payloads, None defaults, permissive fromhex spellings, wrong callback envelopes,
unknown tags, malformed JSON and all structural bounds. A constructor spy proves
the complete source validates before any namespace construction. Unit fixtures
model old lossy materialization while keeping real StateStore hashes/checkpoints;
new recovery rejects those old consistent checkpoints without rewriting them.

F3: inspected exact official utils.decode and const.UNSET_DECIMAL semantics.
All four native Classic Decimal slots (3: filled/remaining; 11: shares/cumQty)
recognize only the four exact SDK sentinel tokens and compare against the actual
Decimal(2**127 - 1) value/type/representation. Ordinary Decimal substitutes and
integer substitutes cannot match. Nonempty legitimate unset tokens are retained
as unknown; empty fields still fail H1 before default conversion. Valid explicit
zero/exponents remain distinct. Unset execution quantities still quarantine under
the unchanged Reducer; orderStatus remains identity-only and never fill accounting.
No unset value becomes zero, a booked quantity or permission.

The existing journal _apply already replays source for append and reopen, so its
implementation/SQLite schema remain unchanged. A recomputed source hash or old
consistent checkpoint cannot bypass either new check. Newly appended invalid
evidence reopens quarantined with exact captures; old inconsistent checkpoints
reject with fixed StorageError and unchanged database bytes. There is no repair,
normalization, replacement, source omission, reservation release or resend.

Actual final verification, existing locked Python 3.12.16 environment, no installs:

- `PYTHONPATH=src python -m pytest -q tests/test_ibkr_bootstrap.py
  tests/test_ibkr_native_persistence.py tests/test_ibkr_native_execution.py
  tests/test_ibkr_callback_bridge.py`: **370 passed**, 1 dependency warning, 2.58s.
- `PYTHONPATH=src python -m pytest -q tests/test_ibkr*.py
  tests/test_durable_execution.py tests/test_fake_execution.py
  tests/test_pinned_execution.py`: **1430 passed**, 3 dependency warnings, 11.94s.
- Full suite required by shared source-decoder/bootstrap changes:
  `PYTHONPATH=src python -m pytest -q`: **5940 passed**, 2527 existing dependency
  deprecation warnings, 182.90s; no failures or skips.
- Official pinned 1052.1 SDK/protobuf 7.36.2, isolated `python -I`, FakeSocket and
  Python audit denial, under `/usr/bin/sandbox-exec -p
  '(version 1) (allow default) (deny network*)'`: Native **28**, Bridge **5**,
  Runtime **7**, Bootstrap **20**, Scoped **19**, prior remediation **8**,
  Wire **30**, Handshake-only **21**, Activation Gate **13**: **151 passed**.
  Includes all original F1 eight cases, full Classic correspondence, valid
  Protobuf pairs, all four Decimal slots/four sentinel tokens, ordinary Decimal,
  integer substitutes, missing/explicit-zero cases, duplicate events, missing/
  delayed commissions, corrections, duplicate End and execution isolation.
- SDK verifier arguments: `--sdk-source <official-pythonclient>`; Handshake uses
  `verify_ibkr_wire.py --handshake-only`. `--f23-only --reproduce-f23` runs against
  rejected source; `--f23-only --f23-synthetic-journals <known-fictional-directory>`
  checks the three old journals reject unchanged. Test flags grant no capability.
- `ruff check .`, `ruff format --check .` (235 files) and diff checks: PASS.
  Existing transaction-boundary crash, journal/checkpoint tampering, recovery,
  reservation retention and Fake-only isolation tests all pass.

Only the Bridge source decoder/envelope checks, bootstrap sentinel comparison,
unit tests, SDK verifier and documentation changed. F1 correspondence guards are
preserved; raw/callback comparison logic only gains strict argument decoding and
correct SDK Decimal semantics. Risk/Kill Switch, Contract A/B, idempotency,
execution core, Reducer, SQLite/codec, native persistence, read-only acquisition
and outbound Broker permissions are unchanged.

No real TWS connection, Broker request/order, actual credentials/.env or historical
private Broker evidence access occurred. No push/PR/merge; all earlier rejected
commits, stashes and unrelated worktrees are preserved. Remaining limits are
unchanged: locally coherent evidence is not authenticated Broker/Paper identity,
complete finances/history, final fees or recovery/execution permission. All results
retain execution_authorized=false and recovery fences. Ready for independent
Astra High targeted re-audit only; no PR delivery self-approval. Paper Execution
and Live Trading remain **NO-GO**.

## Native persistence F1 targeted correspondence remediation (2026-11-13)

Base remains `8ab6f60577ebaf41048c218fea7432c5385781fe`; rejected parent
`beecbc2bc0968666c2770f48856a0ae48aed655d` is preserved in history. Verified the
clean designated branch/worktree before edits. Main/origin-main remain at Base;
no fetch/push or unrelated worktree/stash changes were required. The operator
reports independent F1 MEDIUM rejection; this entry records developer remediation,
not independent acceptance. Exact new local HEAD is supplied after committing.

Before production edits, extended only the official SDK verifier and reproduced
all eight cases on rejected production code, including durable append and reopen.
All returned CONSISTENT_UNVERIFIED; the new quarantine expectations failed in
exactly eight subcases. Preserved eight freshly created **fictional** journals at
`/private/tmp/alphaforge-f1-synthetic-mgqrzbjl`; no historical Broker evidence was
opened. Also repeated rejected behavior using a temporary export of exact rejected
tracked source under OS deny-all-network, without checking out/resetting any branch.

| Retained raw contradiction | Rejected append/reopen | Remediated append/reopen | Old journal reopen |
| --- | --- | --- | --- |
| orderId | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| conId | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| account | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| permId | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| clientId | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| execId | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| commission amount | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |
| execDetailsEnd reqId | CONSISTENT_UNVERIFIED | QUARANTINED | REJECTED |

Inspected pinned SDK 1052.1 decoder processes for Classic 3/11/59, signature
dispatch for 55, utils.decode and Contract/Execution/Commission constructors.
Added a closed four-shape correspondence validator in bootstrap.py, reusing the
unchanged H1 presence/layout checks. It checks every wire position, callback
name/parameter type/value, float bits, Decimal representation and SDK constructor
members (including metadata unused by the Reducer). It emits no objects/events or
financial decisions and inserts no defaults. Official SDK decoding remains the
acquisition parser and the independent oracle for these correspondence rules;
recovery does not construct another decoder or import the SDK.

Native Bridge observations now require exactly one raw capture immediately
followed by one matching callback per Classic packet, with matching packet/message
IDs/generation and valid sequence/time order. Contradictory or missing/extra source
forms produce fixed native_classic_correspondence diagnostics and retain all bytes.
Non-native/read-only observations and Protobuf pairing remain unchanged.

NativeEvidenceJournal._apply already calls replay_native_captures for both append
and reopening, so no persistence/storage implementation change is needed. The
new Bridge check runs on both paths independently of the supplied cached snapshot,
source hash or stored checkpoint. Fresh contradictory records durably quarantine
and reopen quarantined. Old contradictory consistent checkpoints fail comparison
against the newly validated replay and are rejected with fixed StorageError;
the eight old fictional database hashes were unchanged. No migration, repair,
checkpoint replacement, normalization or source omission occurs. Unit fixtures
also reproduce the old acceptance with only the new check disabled, then prove
that restoring the check rejects the old matching journal/checkpoint.

Actual final verification, existing Python 3.12.16 locked environment, no installs:

- `PYTHONPATH=src python -m pytest -q tests/test_ibkr_native_execution.py
  tests/test_ibkr_native_persistence.py`: **158 passed**, 1 dependency warning,
  2.19s (79 native + 79 persistence). Includes 25 new F1 cases; interrupted
  commits/replay, duplicate identity, journal/checkpoint tampering and reservation
  retention regressions also pass.
- `PYTHONPATH=src python -m pytest -q tests/test_ibkr*.py
  tests/test_durable_execution.py tests/test_fake_execution.py
  tests/test_pinned_execution.py`: **1337 passed**, 3 dependency warnings, 10.05s.
- Full suite justified by shared native Bridge/bootstrap validation changes:
  `PYTHONPATH=src python -m pytest -q`: **5847 passed**, 2527 existing dependency
  deprecation warnings, 180.59s; no failures or skips.
- Official pinned SDK 1052.1/protobuf 7.36.2 under macOS Seatbelt
  `/usr/bin/sandbox-exec -p '(version 1) (allow default) (deny network*)'`, isolated
  `python -I` and socket audit denial: Native **26**, Callback Bridge **5**,
  Runtime **7**, Bootstrap **20**, Scoped **19**, prior remediation **8**,
  Wire **30**, Handshake-only **21**, Activation Gate **13**: **149 passed**.
  Native tests check all **52** Classic raw positions and every retained callback
  member type. For modified legal tokens, the actual SDK decodes corresponding
  callback values that pass the validator; changing raw alone quarantines.
  Protobuf missing/extra/reordered pair replay, H1 explicit-zero/missing numeric
  fields, M1 end lifecycle, delayed fees and correction quarantine pass.
- Each verifier uses `--sdk-source <official-pythonclient>`; Handshake uses
  `verify_ibkr_wire.py --handshake-only`. F1 reproduction selects `--f1-only
  --reproduce-f1` against rejected source; remediated legacy checks select
  `--f1-only --f1-synthetic-journals <known-fictional-directory>` and passed all
  eight rejects without rewriting. Reproduction flags change test assertions only.
- `ruff check .`, `ruff format --check .` (235 files), and diff checks: PASS.

Only bootstrap/Bridge, native unit fixtures/tests, official SDK verifier and
documentation changed. Native persistence implementation, SQL/codec, Reducer,
Risk/Kill Switch, Contract A/B, idempotency, Fake-only DurableExecutionCore,
read-only Runtime/Wire and all outbound permissions are unchanged. No real TWS,
Broker request/order, credential/.env or historical private evidence access;
no rebase/reset/push/PR/merge. All prior commits, branches, stashes and worktrees
are retained.

Remaining limitations: coherent forged raw/callback pairs are not authenticated;
Paper identity, financial/history completeness, real reservation ownership,
fee finality and execution recovery remain unverified. Classic support remains
the pinned four shapes at server versions 198..226; incomplete callback objects
are rejected rather than completed with defaults. All reports retain
execution_authorized=false and recovery fences. Ready for independent Astra High
targeted re-audit only; no PR delivery or security self-approval. Paper Execution
and Live Trading remain **NO-GO**.

## Offline IBKR native evidence persistence and recovery V1 (2026-11-13)

Verified fetched `origin/main` and clean local main at exact Base
`8ab6f60577ebaf41048c218fea7432c5385781fe`. PR #54 is merged at that SHA;
post-merge CI [43434492925](https://github.com/liltonyli/AlphaForge/actions/runs/43434492925)
completed SUCCESS, including Tests and Ruff and Frontend verification. No code
changed before this gate passed. Created independent branch/worktree
`feature/ibkr-native-evidence-persistence-v1` /
`/private/tmp/alphaforge-ibkr-native-persistence-v1` from this Base. Exact local
HEAD is reported after committing; no independent review of this candidate is
claimed. Existing stashes, worktrees and all prior branches/history are preserved.

Inspected storage/replay mechanisms before production changes. The implementation
uses an isolated evidence-only profile of unchanged StateStore schema v2, codec,
hash chain, transaction/checkpoint validation and exclusive file lease. No SQLite
migration or execution profile is introduced. DurableExecutionCore stays Fake-only
and rejects this profile. Existing PreparedOrder/idempotency key, Reservation,
Transmission, native Binding/Provenance and order identity contracts are reused.
The unchanged OrderRecord reservation projection checks supplied minimum claims;
the SQL orders table stays empty. This is neither a new ledger nor a reservation
owner, and never books fills or releases funds/shares/fees.

Added versioned, bounded native capture receipts with immutable one-intent and
account/client/session/owner/lease/database/policy registration, original source
bytes and packet/timestamp ordering, source hashes and monotonic quarantine.
The Bridge has an additive offline import helper; it reuses the existing native
projection, raw Classic presence checks, Protobuf/Classic pairing and Reducer.
Default Callback Bridge, read-only acquisition, H1/M1 behavior, financial contracts,
Risk, Kill Switch, SQLite core and idempotency implementations are unchanged.
Exact duplicate receipts are no-ops; duplicate callbacks fold semantically while
captures remain retained. Conflicts, corrections, stale/mismatched evidence and
rewritten prefixes fail closed. Missing fees stay unknown, delayed fees can be
associated, and fee finality/history coverage remain unverified.

Opening replays committed sources and compares the checkpoint. Real subprocess
exit tests before/during/after a SQLite commit demonstrate old-or-committed state;
interrupted replay does not append application records. SQLite can retain a
non-hot rollback sidecar until its next write; no sidecar is manually removed.
Reservations/transmission are immutable supplied claims, retained on every restart
and partial/unknown outcome. All reports explicitly retain execution_authorized=false,
execution_fenced=true and recovery_required=true; no resend/rearm/permit API exists.
Private directories/files require 0700/0600 outside Git and a stable local lease;
public reporting omits source bodies, identities, paths and amounts.

Actual verification using the existing Python 3.12.16 environment matching the
committed uv.lock (no install or dependency changes), with PYTHONPATH=src:

- `python -m pytest -q tests/test_ibkr_native_persistence.py
  tests/test_ibkr_native_execution.py`: **133 passed**, 1 dependency warning,
  2.11s (54 new persistence cases plus 79 native regressions).
- `python -m pytest -q tests/test_ibkr*.py tests/test_durable_execution.py
  tests/test_fake_execution.py tests/test_pinned_execution.py`: **1312 passed**,
  3 dependency warnings, 11.15s.
- Full suite, justified by adding a shared Bridge replay entry:
  `python -m pytest -q`: **5822 passed**, 2527 dependency deprecation warnings,
  180.91s. No failures or skips.
- Official SDK 1052.1/protobuf 7.36.2, pinned 235-file source, isolated `python -I`,
  fictional FakeSocket packets and socket audit denial: Native **23**, Callback
  Bridge **5**, Runtime **7**, Bootstrap **20**, Scoped **19**, prior remediation
  **8**, Wire **30**, Handshake-only **21**, Activation Gate **13**: **146 passed**.
  Each verifier uses `--sdk-source <official-pythonclient>`; Handshake is invoked
  through `tools/verify_ibkr_wire.py --handshake-only` (its helper is not a CLI).
  Native verification includes Classic/Protobuf persistence/restart, duplicate
  folding, delayed fees and required replay capability. H1/M1 regressions pass.
- `ruff check .` and `ruff format --check .`: PASS (235 Python files).

Limitations: local source labels/hash chains are not authenticated Broker evidence;
UTC clocks, history coverage, Paper identity, financial completeness, ownership
of real reservations and final fees remain unverified. No cross-file/account-wide
idempotency, hostile-filesystem/clone protection, fill booking, reconciliation
completion or execution recovery authorization is supplied. Invalid/uncommitted
input cannot be claimed as durably accepted. Further financial/execution integration
requires separate design review and authorization. Details and API boundary are in
`IBKR_NATIVE_PERSISTENCE_RECOVERY_V1.md`.

Ready for independent Astra High audit of this offline evidence milestone only.
No real TWS connection, Broker request, order, credentials/.env or historical private
Broker evidence access occurred. No main modification, push, PR or merge. Paper
Execution and Live Trading remain **NO-GO**.

## Native execution M1 final single-End correction (2026-11-13)

Original Base: `460f2086f03363be91969ccc4c4ab2dcd1d1f7d7`.
Rejected parent: `ce92eb4108cc7c3f97db5cd0c19e6719247cba6b`.
Branch/worktree remain `feature/ibkr-native-execution-evidence-v1` /
`/private/tmp/alphaforge-ibkr-native-execution-v1`. Exact new HEAD is supplied
after the local commit. The independent re-audit reported H1 PASS, M1 FAIL,
Classic/Protobuf Compatibility PASS, Read-Only Isolation PASS and PR DELIVERY
NO-GO. These are operator-supplied audit findings, not new local self-approval.

Before changing production code, the official 1052.1 SDK/FakeSocket verifier
reproduced the remaining failure on ce92eb4: after valid execution/commission
evidence, two independent End(71) packets returned CONSISTENT_UNVERIFIED for
Classic/Classic, Protobuf/Protobuf and both mixed sequences. The new fail-closed
test failed exactly those four subcases; the other 19 tests passed.

The entire production fix replaces two lines in observations._native_fold:
reject a reqId already present in execution_ends with the fixed diagnostic
native_duplicate_execution_end, then append the first marker without deduplication.
No second reducer, state machine or ledger is added. The unchanged Bridge still
pairs one validated Protobuf/Classic packet into one semantic End. Two independent
packets retain both callback captures and distinct packet metadata and quarantine.
Duplicate End followed by Details cannot reopen the query. Cross-request and stale
generation checks, explicit reqId=-1 asynchronous events and delayed commissions
for previously observed executions remain supported as appropriate.

Corrected older tests that treated independent duplicate Ends as permissible;
added direct replay/reduce and official SDK regressions for the single-End
contract. H1 bootstrap, Callback Bridge, Wire, raw-presence checks and source
preservation are byte-for-byte unchanged from ce92eb4. Risk, Kill Switch, SQLite,
idempotency, Contract A/B and execution permissions are untouched. Documentation
now explicitly distinguishes same-packet pairing from independent duplicate Ends.

Actual local verification with the existing Python 3.12.16 locked environment:

- `PYTHONPATH=src python -m pytest -q tests/test_ibkr_native_execution.py`:
  **79 passed**, 1 dependency warning, 0.58s.
- Affected `tests/test_ibkr*.py tests/test_durable_execution.py
  tests/test_fake_execution.py tests/test_pinned_execution.py`:
  **1258 passed**, 3 dependency warnings, 9.80s.
- Full suite, justified by the shared Reducer/replay semantic change:
  `PYTHONPATH=src python -m pytest -q`: **5768 passed**, 2527 existing dependency
  deprecation warnings, 180.34s.
- Official SDK 1052.1/protobuf 7.36.2, isolated `python -I`, pinned source,
  fictional fixtures, controlled FakeSocket and socket audit denial: Native **22**,
  Callback Bridge **5**, Runtime **7**, Bootstrap **20**, Scoped **19**, prior H1/H2
  remediation **8**, Wire **30**, Handshake-only Wire **21**, Activation Gate **13**;
  all **145** checks passed, including H1 empty-field/explicit-zero regressions.
- Ruff lint, Ruff format (232 files) and diff checks passed.

No real TWS connection, Broker request, order, credential/.env or private Broker
evidence access occurred. No reset, rebase, push, PR or merge; all prior history,
main, stashes and worktrees are preserved. Existing limitations remain: source
identity/financial completeness/fee finality are unverified, corrections remain
quarantined, Classic native scope is 198..226 and no native booking/recovery or
execution authorization is implemented. Ready to submit for independent Astra
High targeted re-audit only. PR DELIVERY remains NO-GO pending that review;
Paper Execution and Live Trading remain **NO-GO**.

## Native execution H1/M1 targeted remediation (2026-11-13)

Original Base: `460f2086f03363be91969ccc4c4ab2dcd1d1f7d7`.
Rejected candidate: `d0a058847046668a2a92b84d8e5067ea62c88429`.
Existing branch/worktree: `feature/ibkr-native-execution-evidence-v1` /
`/private/tmp/alphaforge-ibkr-native-execution-v1`. The exact new local HEAD is
supplied after committing; the rejected commit remains its ancestor. No reset,
rebase, amendment, main change, push, PR or merge occurred. Existing stashes and
worktrees were preserved. The independent H1 HIGH / M1 MEDIUM, Security Acceptance
FAIL and PR DELIVERY NO-GO are acknowledged; targeted Astra High re-audit is pending.

Before production modification, official SDK/FakeSocket tests independently
reproduced three rejected-candidate results: blank commission -> 0.0, blank
orderId accepted under a zero-ID pin, and End(71) -> Details(71) -> fee all returned
CONSISTENT_UNVERIFIED. Rejected-behavior assertions passed 14 tests; ordinary
fail-closed assertions failed exactly those three cases. A later independent
temporary archive of the exact rejected Git sources, with only the updated test
verifier copied in, reconfirmed the same behavior: 19 tests, 3 new strict-only
regressions skipped. No historical commit or worktree was changed to reproduce it.

H1 fix: a native-only pre-SDK-interpret hook retains the complete original
comm.read_fields byte tuple in existing bounded capture records. Narrow Classic
layout/presence/representation checks occur before SDK utils.decode can turn
blanks into numeric zero. Existing numeric bounds also reject underflow-to-zero;
SDK values are not substituted or normalized. SDK callbacks remain retained when
emitted, even if defaulted, but failure is permanently quarantined. Callback-only
certification without original fields is rejected. Existing full-consumption,
tail/truncation and packet completion checks remain. Default read-only wrappers
do not install the hook. This profile explicitly supports Classic server versions
198..226; numeric absence is unsupported, optional strings retain their explicit
empty meaning, and unconsumed SDK sentinel metadata never becomes financial zero.

M1 fix: the existing Reducer requires exact int End IDs and the pinned request;
the generation-bound execution_ends set remains idempotent and cannot reopen.
Details owned by an ended query fail with native_details_after_request_end,
including query replays. Explicit asynchronous reqId=-1 notifications and delayed
commissions remain supported; End is not a blanket callback barrier. Cross-request
and stale-generation sources remain fail-closed and retained. No new query issuer,
state machine, ledger, financial admission or execution capability was added.

Actual verification, existing locked Python 3.12.16 environment:

- `PYTHONPATH=src python -m pytest -q tests/test_ibkr_native_execution.py`:
  **77 passed**, 1 dependency warning, 0.55s.
- Native plus wire/ingress checks: `python -m pytest -q
  tests/test_ibkr_native_execution.py tests/test_ibkr_wire.py
  tests/test_ibkr_io_ordering.py`: **98 passed**, 1 dependency warning, 0.51s.
- Affected `tests/test_ibkr*.py tests/test_durable_execution.py
  tests/test_fake_execution.py tests/test_pinned_execution.py`:
  **1256 passed**, 3 dependency warnings, 10.27s.
- Final full suite `PYTHONPATH=src python -m pytest -q`: **5766 passed**,
  2527 existing dependency deprecation warnings, 179.96s.
- `ruff check .`, `ruff format --check .` (232 files) and diff checks passed.
- Official SDK 1052.1 / protobuf 7.36.2, isolated `python -I`, pinned source and
  controlled FakeSocket, with real socket audit denial: native verifier **19**,
  Callback Bridge **5**, Runtime **7**, Bootstrap **20**, Scoped **19**, existing
  H1/H2 remediation **8**, Wire **30**, Handshake-only Wire **21**, Activation Gate
  **13**; all **142** checks passed, including per-field native negative subtests.
  The original H1/M1 counterexamples now return QUARANTINED. Explicit-zero
  Classic/Protobuf, asynchronous post-End details and delayed fees remain valid
  unverified observations. The final native SDK verifier was rerun successfully
  after removing an unnecessary tuple copy so all original tokens are retained.

Risk, Kill Switch, SQLite execution core, Contract A/B, idempotency, admission and
execution protections are untouched. No credentials, .env, private Broker evidence,
real TWS/Broker interaction, order or account-setting change occurred. Remaining
limitations include unsupported older Classic layouts, unverified origin/identity,
missing fee finality/completeness, quarantined corrections and no durable native
booking/recovery. PR DELIVERY remains NO-GO pending independent re-audit; Paper
Execution and Live Trading remain **NO-GO**. No self-approval is claimed.

## Offline IBKR native execution evidence V1 (2026-11-13)

Base: `460f2086f03363be91969ccc4c4ab2dcd1d1f7d7`.
Branch/worktree: `feature/ibkr-native-execution-evidence-v1` /
`/private/tmp/alphaforge-ibkr-native-execution-v1`.
The exact local HEAD is supplied in delivery after committing. Fetched main
matched Base. Before any code changes, PR #53 was confirmed merged at Base and
its post-merge main push CI run 43419435779 was completed/success: Tests and Ruff
and Frontend verification both passed. Main and prior worktrees/stashes remain
unchanged; no push, PR or merge was performed for this milestone.

Extended the existing CallbackBridge/bootstrap/observations Reducer with an
explicit nonempty native-order pin opt-in. Pins bind account, nonzero clientId,
orderId (including explicit zero), positive int64 permId, conId and symbol.
Native execution/commission/end/status-identity facts use the existing Event
sequence and replay/reduce path; no second financial state machine or ledger.
Default read-only catalogs, Collector/Runtime/Wire, launchers and outbound scope
remain unchanged and reject execution callbacks. No SDK requests are added.

Raw callback source and protobuf presence survive capture. Classic/Protobuf
dual dispatch is paired in one fully validated packet; only one typed projection
folds. The official 1052.1 End callback's wrong parameter/type annotation has a
narrow checked compatibility path to the decoder's actual generated End type.
Execution enum data and native Decimal/float representations are preserved;
STK UNSET strike remains a sentinel, not an inferred zero. Partial/trailing
Classic packets, missing protobuf fields, unknown fields and conflicting halves
quarantine evidence. Packet completion must explicitly certify full validation.

Exact execId duplicates do not duplicate execution observations, including query
replays with another reqId. Fees associate by exact execId; missing fees stay
None, early fees remain orphan observations and delayed fees can resolve that
incompleteness. Conflicting identities/duplicates, unsupported execution/fee
fields and uncertain/corrected execId families quarantine the prefix with source
retained. orderStatus corroborates identity only, never fill accounting. No
totals, booking, reservation release, settlement or recovery is inferred.

Native reports are INCOMPLETE/QUARANTINED/CONSISTENT_UNVERIFIED, never scoped
COMPLETE. execution_authorized=false and stream_complete=false are permanent.
Public JSON omits private identity/source/amounts and uses null, not zero, when
no valid snapshot exists. Native evidence is not cast to FakeObservation or
ingested into SQLite; existing durable codecs/idempotency and fake-only guards
remain unchanged, as do Risk, Kill Switch, Contract A/B and admission contracts.

Actual verification (existing Python 3.12.16 environment; no dependency changes):

- `PYTHONPATH=src python -m pytest -q tests/test_ibkr_native_execution.py`:
  **51 passed**, 1 dependency warning, 0.51s.
- Affected command: `PYTHONPATH=src python -m pytest -q tests/test_ibkr*.py
  tests/test_durable_execution.py tests/test_fake_execution.py
  tests/test_pinned_execution.py`: **1230 passed**, 3 dependency warnings, 10.88s.
- Final full-suite `PYTHONPATH=src python -m pytest -q`: **5740 passed**,
  2527 existing dependency deprecation warnings, 186.67s. This covers the shared
  Bridge/Reducer changes and existing durable/idempotency/ledger protections.
- `ruff check .`: passed; `ruff format --check .`: 232 files already formatted.
- Pinned SDK 1052.1 / protobuf 7.36.2 verification with isolated `python -I`,
  real socket audit denial, fictional fixtures and existing controlled FakeSocket:
  new native verifier **11 passed** (plus per-field subtests); existing scoped
  **19**, remediation/H1/H2 **8**, bootstrap **20**, Callback Bridge **5**,
  Runtime **7**, all passed. Source manifest/setup/import pins are unchanged.
  The native verifier opens no connection and emits no outbound bytes.

Remaining limitations: identity pins and captured origin are not independently
authenticated Paper identity, completeness, fee finality or financial admission.
No native durable-ingestion/booking or execution/recovery authority is added.
Correction semantics remain quarantined. Independent Astra High audit is pending;
no acceptance is claimed. No credentials, .env, private Broker evidence, real
TWS connection, Broker request or order occurred. Paper Execution and Live
Trading remain **NO-GO**.

## Offline IBKR execution evidence/admission contracts V1 (2026-11-13)

Base: `92973e611073e55c853f72585c8a70f28d8457e2`.
Branch: `feature/ibkr-offline-execution-evidence-admission-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-execution-foundation-v1`.
Exact committed HEAD is supplied in the local delivery report, avoiding a
self-referential commit hash in this record. Main and all prior worktrees/stashes
were preserved. Local `origin/main` equals Base; no fetch or other network action
was performed because this task expressly forbids network access. Remote
freshness is consequently unverified.

Added bounded versioned offline records for session/account identity, restrictions,
native contracts, USD financial tags, all-client orders, local cash/fee/share
reservations, liability cutoffs, full-candidate fees, ownership and quotations.
Provenance separates broker observations, operator attestations, persisted local
claims, synthetic fixtures and unsupported claims. Every node binds exact
account/session/clientId/owner/lease/database/revision/policy and original UTC
acquisition times. Other-contract positions/reservations require explicit absence;
unknown is never zero. Duplicate and mismatched claims fail closed.

Added pure `ibkr_paper_simulated_budget_v1` BUY/SELL consistency assessment.
Existing runtime graph validation, Decimal bounds/context, admission vocabulary,
fee categories, intent/limits, content hashing and risk projection are reused.
Cap is floorCent(min(explicit budget, cash, buying power)); BUY reserves limit
notional plus the full fee budget, SELL reserves owned shares plus the full fee
budget without borrowing proceeds. Unsupported/missing all-fill fee or liability
coverage cannot pass. Derived amounts stay within existing numeric bounds.

All reports permanently expose execution_authorized=false, funding_admitted=false,
identity_admitted=false, authenticated=false and trading_authorized=false.
CONSISTENT_UNVERIFIED is only supplied-claim consistency; reports reject Boolean
use and public JSON excludes private identifiers, source material and amounts.
Contract A/B, Alpaca funding, risk, Kill Switch, durable execution, idempotency,
SQLite, Bridge/Collector/Runtime/Wire and all fake-only protections are unchanged.
No launcher, permit issuer, orders, cancellation or SDK integration was added.

Actual local verification with Python 3.12.16 and the existing environment
(no installation or lockfile change), `PYTHONPATH=src`:

- `python -m pytest -q tests/test_ibkr_execution_admission.py`: **174 passed**,
  1 dependency deprecation warning, 0.87s.
- Affected regression command: `python -m pytest -q tests/test_ibkr*.py
  tests/test_financial*.py tests/test_paper_spending_cap.py tests/test_paper.py
  tests/test_fake_execution.py tests/test_durable_execution.py
  tests/test_owner_session.py tests/test_owner_session_safety.py
  tests/test_reconciliation.py tests/test_readiness.py`: **2263 passed**,
  60 dependency deprecation warnings, 42.96s (includes the 174 new cases).
- `ruff check .`: passed; `ruff format --check .`: 229 files already formatted.
- Shared contracts were not modified; the affected regressions cover their
  financial, risk, execution, ownership, readiness and reconciliation consumers.
  The full unrelated suite and official SDK verifier were not rerun: no SDK or
  shared implementation was changed by this pure offline foundation.

Negative coverage includes Live/UNKNOWN sessions; exact binding mismatches;
wrong provenance roles; incomplete/stale financials; missing liabilities;
borrowing; unsupported/missing/insufficient fees; unresolved/duplicate orders;
invalid balances; conflicting reservations; insufficient SELL ownership;
unsupported contracts/orders; future/reversed clocks; expiry; version/type/size
bounds; rounding isolation; and risk integration. Fixtures are fictional; I/O and
execution seams are trapped in the new tests.

External blockers remain: independently authenticated Paper identity, complete
liability/ownership/borrowing evidence, an applicable reviewed IBKR fee policy,
trusted quotation/session evidence and current authorization/revocation authority.
Positive funding admission, Paper Execution and Live Trading remain **NO-GO**.
Independent Astra High audit is pending; no acceptance is claimed. No credentials,
environment secrets, historical private Broker evidence or Broker interaction
were accessed. No push, PR or merge was performed.

## Scoped acquisition B1 entry and final targeted remediation (2026-11-12)

Original Base: `426ecc34078d5e10a34bfa29e82ace40cfea15db`.
Rejected candidate: `9394f7dd32894942ff5d94b3149d193f60344ce3`.
First remediation commit: `58e7ef2ff5dcabc63b3a18292827ebd8741a5b0f`.
Branch/worktree remain `feature/ibkr-paper-scoped-readonly-acquisition-v1` /
`../AlphaForge-ibkr-scoped-ro`. The exact final HEAD is delivered in the local
audit manifest and handoff after committing this record. The rejected candidate's
Security Acceptance FAIL, PR DELIVERY NO-GO and Real Scoped Acquisition NO-GO
are acknowledged. Independent Astra High re-audit is pending; no external
acceptance or real Scoped Acquisition/Paper Execution GO is claimed.

H1 and H2 were reproduced before fixing them with the pinned official SDK and
fake transport: both exact counterexamples incorrectly reached COMPLETE. They
now fail closed as INCOMPLETE with original packet evidence preserved. Classic
processors must consume their actual SDK iterator fully; signature dispatch
requires exact field count. No new acquisition dispatch precedes complete packet
validation. WriteReceipt separates begin/completion; provenance requires first
ingress strictly after the complete outbound record. Bounded writer-priority
I/O admission serializes socket operations and evidence commits, preventing
concurrent trace-order inversion and reader starvation. No broker-side causality
or unread kernel-arrival time is inferred.

B1 is implemented through a separate production-capable default-disabled
`tools/ibkr_scoped_once.py` entry. It reuses the existing Handshake terminal,
private preflight/evidence writer, pinned SDK provisioning, lease/approval and
unfenced-run hold infrastructure. Scoped JSON requires a distinct operation and
exact bounded summary/request/client scopes. Native config validation, a fresh
UTC preflight, hidden exact account confirmation and a fresh scoped intent-hash
phrase are mandatory. The `snapshot` approval purpose is distinct from
`handshake_only`; previous handshake evidence/permission cannot authorize it.

Production handoff uses the existing real socket constructor only after the
private intent and approval persist. The boundary rechecks active scope,
clientId, purpose, generation, activation identity, evidence, lease and deadline
at invocation/capture; uncertainty latches denial. Method/message-ID allowlists,
serial queries/end markers, native cancels, deadlines and cleanup remain narrow.
Reports require physical closure/native close/lifecycle evidence/lease release
and keep Paper/Read-Only UNKNOWN, financial completeness/execution authorization
false. Public launcher accepts no factory, approval flag or environment permit.
The existing offline callable still requires a controlled fake factory.

No real entry run occurred. Production-issuer tests substitute only the
module-local socket constructor with a fake, exercising the original production
activation claim/open-once path after approval. No real socket is created. Tests
reject scope/confirmation bypass, stale approval, post-approval request/client/
message-ID escalation, absent evidence, ambiguous callbacks and failed physical
close; unresolved closure retains the lease and blocks another run.

Final actual verification from the designated worktree, committed uv.lock and
stable external virtualenv `/private/tmp/alphaforge-scoped-final-venv`:

- Full Pytest: **5515 passed**, 2528 warnings, 180.05 seconds; zero
  skipped/errors/failures. Shared protocol/authorization changes required it.
- All twelve IBKR suites: **668 passed**, 2 warnings, 3.27 seconds.
- Official SDK: remediation **8**, scoped **19**, Wire **30**, Bootstrap **20**,
  Handshake **21**, Activation Gate **13**, Bridge **5**, Runtime **7** unittest
  tests passed: **123 total**. Parameter subcases and earlier milestone tests are
  not added again. Python 3.12.16, SDK 1052.1 and protobuf 7.36.2, pinned 235-file
  SDK/setup source integrity, OS network/private-directory denial and Python
  socket audit denial were active. All account data and peers were synthetic.
- Ruff lint and format check passed (**222 files**); git diff --check passed.
- Preliminary before/after and final logs/JUnit remain outside Git under
  `/private/tmp/alphaforge-remediation-*`; the final manifest binds their hashes.

At expiry the autonomous reader may already have fenced the transport. The
timeout test now requires either an evidenced cancel or an explicit
subscription_cleanup_failed with INCOMPLETE and physical fencing. It never
claims cancellation success from an attempt. In-window native cancellation
remains mandatory in positive complete-sequence tests. Warnings are retained,
including existing calendar/NumPy deprecations and the fork warning.

Changed files relative to the rejected candidate (15):

- `src/alphaforge/ibkr/activation_gate.py`
- `src/alphaforge/ibkr/handshake.py`
- `src/alphaforge/ibkr/scoped_acquisition.py`
- `src/alphaforge/ibkr/wire.py`
- `src/alphaforge/ibkr/wire_transport.py`
- `tests/test_ibkr_io_ordering.py`
- `tests/test_ibkr_scoped_activation.py`
- `tests/test_ibkr_scoped_acquisition.py`
- `tests/test_ibkr_wire.py`
- `tools/ibkr_scoped_once.py`
- `tools/verify_ibkr_remediation.py`
- `tools/verify_ibkr_scoped.py`
- `docs/IBKR_SCOPED_READONLY_ACQUISITION_V1.md` (marked historical/rejected)
- `docs/IBKR_SCOPED_REMEDIATION_V1.md`
- `docs/PROGRESS.md`

Remaining limitations: independent security re-audit is required; real TWS
behavior, Paper authentication and Read-Only settings remain unverified. Serial
scoped snapshots are not atomic financial views or every manual order. Trusted
Python seams/cooperative leases are not hostile-code containment. Bounded native
evidence is buffered until final preservation and may be lost on abrupt death
without a successful result. These are explicit limits, not authorization to
connect, trade or promote a GO decision. No further implementation blocker was
identified by developer verification; independent acceptance remains outstanding.

No real TWS/Broker interaction, credentials/.env/existing private evidence access,
Paper order/Live trading, paid purchase, Risk/Kill Switch/Contract A/B/execution
core change, push, PR or merge occurred. main and existing stashes/other worktrees
are preserved. New spending: USD 0. Stop after local handoff for Astra High
re-audit. See `IBKR_SCOPED_REMEDIATION_V1.md` for the current contract.

## Scoped acquisition H1/H2 protocol remediation (2026-11-12)

Original Base: `426ecc34078d5e10a34bfa29e82ace40cfea15db`.
Rejected candidate / remediation parent:
`9394f7dd32894942ff5d94b3149d193f60344ce3`.
Independent audit rejected that candidate: Security Acceptance FAIL, PR Delivery
NO-GO and Real Scoped Acquisition NO-GO. This developer milestone does not change
those verdicts or claim external acceptance. B1 activation work remains pending
in this first remediation commit.

Before changing the protocol code, reproduced both H1 and H2 with the pinned
official SDK 1052.1 and controlled fake transport: Classic Position plus an extra
field incorrectly completed; summary ingress acquired between write_begin and
completed outbound write also incorrectly completed. Both reproduction assertions
passed against the rejected source tree. The before log is retained at
`/private/tmp/alphaforge-remediation-before.log` outside Git; no broker data or
existing private evidence was used.

H1: inspected SDK iterator processors and signature dispatch. Owned Classic
processor entries now require exhaustion of the actual SDK field iterator;
signature entries require the complete native parameter count before callback
dispatch. SDK parsing remains unchanged. Incomplete messages fail closed, and
packet ownership prevents a supported prefix from dispatching a new acquisition
request before final validation. Native packet bytes remain in private evidence.

H2: WriteReceipt now records begin and demonstrable completion separately. A
request window requires ingress strictly after its completed outbound record,
never merely after write_begin. Existing FramedConnection serializes socket I/O
and evidence commits, with bounded writer-priority admission to prevent reader
starvation. An acquired read cannot be recorded after a concurrent completed
write. Early reentrant fake ingress retains its earlier sequence and is rejected
even if a later write succeeds. This proves acquisition ordering only, not
broker-side causality or kernel-arrival time for bytes not yet read.

Actual designated-worktree verification: protocol/Runtime/Wire Pytest **104
passed**, 1 dependency warning, 0.67 seconds; official SDK remediation **3 unittest
tests passed** (including both exact counterexamples and extra/missing-field
subcases across ten supported Classic shapes); Ruff lint and git diff --check
passed. Concurrency tests cover partial writes, delayed ingress evidence commits,
concurrent readers/writers and failed partial writes. A first naive shared mutex
starved writes; bounded writer priority fixed it before this milestone.

No real TWS connection, Broker request, credentials/.env/private broker evidence
access, order/trading action, Risk/Kill Switch/Contract A/B/execution-core change,
push, PR or merge occurred. Existing worktrees/stashes are preserved; main is
unchanged. Full regression is required after the shared protocol and B1 changes
are combined. No real Scoped Acquisition GO or Paper Execution GO is declared.

## IBKR Paper scoped read-only acquisition V1 — offline developer milestone (2026-11-12)

Base: `426ecc34078d5e10a34bfa29e82ace40cfea15db`. Worktree:
`../AlphaForge-ibkr-scoped-ro`; branch:
`feature/ibkr-paper-scoped-readonly-acquisition-v1`.
The exact final HEAD is delivered with the local audit manifest after committing
this record. Independent Astra High review has not occurred or been approved.
No real Scoped Acquisition GO or Paper Execution GO is declared.

Inspected the existing Collector, Runtime, Wire, Callback Bridge, observation
reducer, Bootstrap, Handshake and Activation Gate before implementation. Reused
those components and the existing single-use approval/local lease handoff.
Added a default-inert scoped adapter and operator gate that can issue only a
controlled fake-transport activation, bound to exact account/config, endpoint,
nonzero clientId, request arguments, generation, PID, reserved lease epoch and
expiry. Native reqAccountSummary, reqPositions and reqAllOpenOrders run serially
with matching end markers, native cancellations and bounded cleanup. There is
no real scoped issuer/CLI, retry, credential input or execution authority.

Full Wire acquisition now supports the explicitly admitted official SDK 1052.1
Protobuf/Classic snapshot pairs. Both native sources and packet IDs survive;
only a validated classic half folds/routes once. Missing required protobuf
fields are not filled from SDK defaults. Unknown fields, incomplete/conflicting
pairs, signed-zero representation changes, foreign account/client evidence and
preacquired data fail closed. Collector intents cannot produce a new SDK query
until the complete triggering packet has decoded and passed final pairing
validation, including reentrant polling. The Wire boundary also denies query
invocation during decoding.

Found and fixed a shared Runtime shutdown gap: evidence capacity exhaustion on
native close could conceal evidence loss behind a retained complete prefix.
Final close evidence is now checked before accepting a snapshot; missing native
close callbacks also block completeness. Failed physical fencing retains the
lease. Private evidence uses the existing exclusive durable writer; redacted
success is returned only after raw evidence and result persistence. Request and
dispatch provenance are included in private evidence. Collector hashes now bind
packet/message metadata in addition to original sources.

Actual verification of the final code from the designated Git worktree:

- `uv sync --locked`: passed, committed uv.lock unchanged. Final stable test
  environment: `/private/tmp/alphaforge-scoped-final-venv`, Python 3.12.16.
- All ten IBKR Pytest suites: **650 passed**, 2 warnings, 7.67 seconds.
- Process-isolation environment recheck: **9 passed**, 3 warnings, 11.67 seconds.
- Full Pytest: **5497 passed**, 2528 warnings, 188.34 seconds.
  Full-suite execution was required by the shared Bridge/Collector/Runtime/Wire
  changes. No test was skipped to obtain this result.
- Official SDK, verified against the existing 235-file/setup source pins:
  scoped **19**, Wire **30**, Bootstrap **20**, Handshake **21**, Activation Gate
  **13**, Callback Bridge **5**, Runtime **7** unittest tests passed (**115 total**;
  parameter subcases are not added to these counts). Python 3.12.16, SDK 1052.1
  and protobuf 7.36.2 were asserted. OS network/credential-read denial and Python
  socket audit denial were active. Every peer/account was explicitly fictional.
- Ruff lint and format check: passed, **217 Python files**; git diff --check
  passed. No financial reducer, Risk, Kill Switch, Contract A/B or execution
  safety core file changed.

Verification environment issues were diagnosed without weakening product tests:
an initial source-archive run had 5496 passes and one Git-provenance failure
because the archive lacked .git. An extra OS profile initially denied pytest's
/dev/null logging sink. The worktree-local editable .pth was repeatedly marked
hidden by the host, producing 41 child-import failures (5456 passes). An external
locked virtualenv fixed parent/child imports; the final complete suite above
ran with OS network denial and private-directory read denial still active.
The preliminary failure log is retained outside Git for transparency.

Changed files (14):

- `src/alphaforge/ibkr/activation_gate.py`
- `src/alphaforge/ibkr/bootstrap.py`
- `src/alphaforge/ibkr/callback_bridge.py`
- `src/alphaforge/ibkr/collector.py`
- `src/alphaforge/ibkr/handshake.py`
- `src/alphaforge/ibkr/runtime.py`
- `src/alphaforge/ibkr/wire.py`
- `src/alphaforge/ibkr/wire_transport.py`
- `src/alphaforge/ibkr/scoped_acquisition.py`
- `tests/test_ibkr_scoped_acquisition.py`
- `tools/verify_ibkr_wire.py`
- `tools/verify_ibkr_scoped.py`
- `docs/IBKR_SCOPED_READONLY_ACQUISITION_V1.md`
- `docs/PROGRESS.md`

Remaining limitations: no authenticated Paper identity, verified Read-Only
configuration or real TWS behavior has been established. Scoped observations are
serial, not atomic, and all-API-open-orders is not every manual/non-API order.
Financial completeness and execution authorization remain false. Python test
seams and cooperative leases are not a hostile-code or same-user security
boundary. In-memory native evidence can be lost on abrupt process death before
final preservation; no successful result is then delivered. Real activation
requires separate authorization/review and is outside this offline task.

No real TWS connection, real Broker request/order, credential/private broker
evidence read, paid service/purchase, trading enablement, push, PR or merge was
performed. Existing stashes/worktrees/private evidence were preserved. New
spending: USD 0; research capital and development budgets remain separate.
See `IBKR_SCOPED_READONLY_ACQUISITION_V1.md` for the exact scope and limitations.

## Server-226 protobuf handshake compatibility correction

Base: local main and origin/main both at
`0dc8dba43a118b2007a6d6c901a1553a5d4782ea`, clean main, all three stashes and
existing worktrees preserved. Work is isolated on
`feature/ibkr-protobuf-handshake-compatibility`. No network lookup was needed.

Read the two existing real handshake evidence sets locally without modifying or
exporting them. Both retained the diagnosed callback sequence: connectAck,
nextValidIdProtoBuf, connectionClosed, nextValidId; acquired frame types included
209, 215 and 204. Both recorded physical closure and lease release. These are
existing observations, not connections made by this task. No private paths,
account numbers, approval tokens or raw broker payloads are fixtures or Git files.

Before production modification, reproduced that exact failure offline against
the pinned official SDK 1052.1 and a controlled fake peer using fictional data:
unsupported protobuf invalidated the Collector, closed inside the SDK's first
callback, left acquired ingress pending and caused its classic half to arrive
after finish. Assertions reproduced collector_invalid, callback_after_finish,
wire_pending_ingress_at_close and sdk_boundary_violation, with hello/startApi
only, successful physical close and lease release. This last problem is a
generic boundary flag also set by wire ingress faults, not proof of order/query
transmission. The reproduction script remains outside Git.

Production changes are limited to bootstrap source-consistency helpers, Bridge
capture/projection, the existing Collector's provisional-pair handling, a Wire
packet-dispatch hook and handshake acceptance timing. Only the handshake adapter
opts into actual generated NextValidId/ManagedAccounts/ErrorMessage types from
official EWrapper annotations. Required field presence, unknown fields, exact
protobuf/classic values/types and same-packet pairing are checked. Both original
captures survive; only the classic half is routed and folded once through the
existing contracts. Default snapshot protobuf behavior and the audited reducer
are unchanged.

Handshake acceptance now follows the complete SDK packet and the bounded drain
of acquired ingress. There is no new protocol/Collector/reducer, arbitrary sleep,
quiet-period guarantee, deadline extension, request permission, retry or fallback.
Pending bytes at physical close still prevent acceptance. Paper and Read-Only
remain UNKNOWN; financial completeness and execution authorization remain false.

New developer finding, reproduced by a failing fake-SDK assertion and corrected:
loss of the native close callback at the event cap could previously leave the
retained handshake prefix looking OBSERVED. A separate original-main reproduction
with a fictional classic peer and max_events=3 confirmed OBSERVED alongside
event_bound_evidence_loss before this correction. The final handshake now rejects
post-close evidence problems except the expected connection_closed,
local_disconnect and reducer:incomplete_stream diagnostics. Capacity exhaustion
cannot produce false acceptance. Physical close and retained-lease failure
behavior remain unchanged.

Developer verification, separate from pending Astra High independent review:

- Focused Bridge/Collector/handshake/Wire/activation plus new provenance suite:
  **303 passed**, 1 existing dependency warning.
- Nine IBKR suites plus credential/local-inventory security and pinned/durable/
  fake execution regression: **1076 passed**, 63 existing dependency warnings.
- Official-SDK opt-in verification under the existing OS deny-network/credential
  profile, scrubbed environment and Python socket denial: bootstrap **20**, native
  handshake **21**, activation gate **13**, full Wire **30**, default Bridge **5**
  unittest tests passed (**89 total**, subcases not added to these counts).
- Full Pytest: **5489 passed**, 2527 existing dependency warnings, 181.49 seconds;
  justified by shared Bridge/Collector/Wire changes.
- Ruff lint, Ruff format check (**213 files**) and `git diff --check`: passed.

The new SDK verifier includes DU/DUR pins and order variations; every required
field missing; conflicting halves/next IDs; foreign/additional/malformed accounts;
benign/fatal errors; missing/duplicate/wrong-type/stale callbacks; unknown messages
and fields; deadlines; partial/racing/pending ingress; queue/event bounds; physical
close failure retaining the lease; immutable source replay; and forbidden SDK
operations. Assertions also verify successful full bootstrap with no query,
permission elevation, retry or reconnect. Existing SDK sources, dependencies,
approval/account pinning, Risk, Kill Switch, Contract A/B and financial/execution
production modules are unchanged.

Remaining limitations: real corrected TWS behavior has not been observed; all
other protobuf variants and unsolicited data/config callbacks remain INCOMPLETE.
Queue-empty is not a server-side completion marker; a close-time ingress race
still deliberately rejects. Missing mandatory protobuf fields are rejected even
if the SDK could synthesize defaults. Local leases cannot exclude unrelated
clients; trusted Python restrictions are not an OS sandbox. This commit requires
Astra High independent review before any separately authorized fresh preflight
and per-attempt real handshake. No new connection, credential/account query,
order, push, PR or merge was performed. Paper execution and Live trading remain
**NO-GO**.

## IBKR DUR Paper account compatibility correction

Baseline: local and GitHub main both verified at
`db3a6d42435e09fe9f324a5c010d0156f1be9a3d`; main was clean. Work is isolated on
`feature/ibkr-paper-dur-account-compatibility` in its own worktree. All three
existing stashes and prior worktrees are preserved. Before modification, isolated
offline probes independently reproduced `invalid_account` for fictional
`DUR1234567` in both the observation policy and activation preflight parser.

The operator supplied evidence that Client Portal separately labels a DUR value
as the Paper Trading Account Number, distinct from the Paper Trading Username.
No Portal/account/credential access or real TWS connection was used to inspect
that evidence. The sole production change extends the shared policy validator
from ASCII `DU[0-9]+` to `DU[0-9]+` or `DUR[0-9]+`, retaining its 32-character
bound and nonempty digit suffix without inventing a fixed digit count. No account
is normalized, rewritten, truncated or inferred. The complete literal account
pin, including its prefix and any leading zeroes, remains exact configuration.

Synthetic tests cover both formats through complete reducer/Bridge/Collector
snapshots, replay/incremental equivalence, each account-bearing callback,
same-digits/different-prefix mismatch, foreign/Live/malformed/username-like IDs,
additional managed accounts and unchanged SDK-shaped inputs. Preflight tests
verify the full account remains bound to the configuration hash. Handshake tests
retain default-disabled approval gates and no-query progression. The official
SDK fake-socket verifier adds DUR success, operator/native mismatches, private raw
source retention and redacted public evidence. Successful fake observation still
leaves Paper/Read-Only UNKNOWN and financial completeness/execution permission
false. Format admission or exact matching alone never authenticates Paper.

Developer verification (not independent acceptance), using the committed lock,
existing Python 3.12.16/protobuf 7.36.2 environment and no dependency installation:

- Focused observation/Bridge/Collector/handshake/activation suites: **528 passed**,
  1 existing dependency warning.
- Eight IBKR suites plus credential/local-inventory security and pinned/durable/
  fake execution regression: **1066 passed**, 63 existing dependency warnings.
- Official SDK 1052.1 activation-gate verifier: **12 unittest tests passed** under
  the macOS deny-network/deny-credential profile, scrubbed environment and Python
  socket audit denial. All connection attempts used the controlled fake socket;
  outbound frames stayed hello/startApi only, with no account/config/order query.
- Full Pytest: **5479 passed**, 2527 existing dependency warnings, 179.84 seconds;
  justified because the policy validator is shared by every observation/admission
  path. This includes the unchanged financial, execution and Kill Switch suites.
- Ruff lint, Ruff format check (**210 files**) and `git diff --check`: passed.

Activation/approval, exact callback identity, Collector, Runtime, Wire, SDK pins,
financial/execution and Kill Switch production code are unchanged. Operator
attestations are not authenticated Paper/Read-Only proof. Real TWS interoperability,
protobuf dual bootstrap and all previously documented runtime limitations remain
unverified/unchanged. No push, PR, merge, real TWS connection, credential/account
access or order operation is authorized or performed. Stop after the local commit
for Astra High independent targeted audit; that acceptance is pending. The first
real handshake still requires separate explicit authorization. Paper execution
and Live trading remain **NO-GO**.

## Activation gate F1 targeted remediation

Baseline: exact audited branch HEAD
`481f5d43a6eef617f2917ab3ebd364f39b725c5c`, clean feature/main worktrees and
unchanged three stashes. Independently reproduced F1 before production changes:
a synthetic 0600 FIFO with no writer blocked read_preflight for two seconds;
the child was killed/reaped. The new FIFO regression also failed on that original
source with a five-second subprocess timeout before the fix was applied.

The only production correction adds O_NONBLOCK to the existing O_RDONLY,
O_NOFOLLOW and O_CLOEXEC open. The opened descriptor is still fstat-checked for a
regular file, current owner, 0600 permissions and one link before any read. Size,
suffix/directory protections and unconditional descriptor cleanup are unchanged.
No approval, identity, SDK restriction, Collector, risk or execution code changed.

After correction the independent FIFO probe rejected in 0.466 seconds with
private_preflight_file. New bounded child-process regressions cover FIFO and
directory rejection before read/approval/SDK/socket calls and verify both opened
descriptors are closed. Existing valid-file, symlink, hardlink, permission, size
and malformed-content checks remain passing. Developer verification: focused
activation gate **27 passed**, 1 existing warning; affected IBKR/security/execution
regression **944 passed**, 63 existing warnings; Ruff lint and format (**210 files**)
and git diff checks passed. No full-suite or SDK verifier rerun was necessary for
this isolated open-flag correction; no real SDK/socket/credential/TWS operation
was invoked by the new regression. All fixtures are synthetic.

Commit this incremental fix locally only; stop for Astra High targeted re-review.
No push/PR/merge or real TWS connection. Paper execution and Live trading remain
NO-GO. Main, unrelated documents, existing worktrees and all stashes are preserved.

## IBKR Paper handshake activation gate V1

Verified exact local/remote main
`8b11d79f13239c87f02ba5d5063fd5de55012075`, clean main and all three existing
stashes. Reused merged PR #42–47 and the reviewed private handshake handoff.
Created independent `feature/ibkr-paper-handshake-activation-gate-v1` at
`/private/tmp/alphaforge-ibkr-activation-gate-v1`. Main, unrelated documentation,
stashes and prior worktrees remain unchanged. This is OFFLINE development;
independent Astra High acceptance of this revision is pending.

Added the dedicated isolated launcher tools/ibkr_handshake_once.py and its
activation_gate module. The production path requires explicit private preflight
JSON, the pinned Python/protobuf environment and verified official SDK 1052.1
source/setup bytes, an already reserved nonzero clientId lease, hidden exact-account
confirmation and an exact one-attempt phrase from the controlling terminal. Its
random attempt ID/scope digest binds full configuration, operation, preflight,
SDK pin, lease epoch and expiry. No --yes, environment, boolean or saved approval
file can activate the CLI. Missing, expired or replayed responses do not connect.
SDK provisioning stages verified bytes without installation or setup execution.

After human confirmation, the existing one-shot receipt and handshake adapter
receive the same reserved lease, bind its epoch/generation and enforce the shorter
handshake deadline. A small Runtime lease-acquisition seam preserves default
behavior while avoiding release/reacquisition across approval. The existing
Collector/Wire/Bridge/reducer and their operation/message gates remain the sole
acquisition implementation. Only protocol hello/startApi/disconnect are allowed;
no data, market, configuration, order, cancellation, binding or whatIf requests
are issued. There is no retry, reconnect or Live fallback.

Private acquisition IO uses explicit owned 0700 directories outside Git and
exclusive 0600 bounded, durable JSON files. Original callback sources and Wire
bytes/times/order are retained privately; public diagnostics expose redacted
attempt/version/identity-match/closure/lease information and never full account
IDs or arbitrary exception strings. A failed physical close retains the adapter
and lease and blocks new runs. The CLI stays alive for manual intervention,
including after terminal loss. Explicit operator process termination closes OS
descriptors; process-local flock ownership cannot survive process exit/crash.

OBSERVED/MATCH still do not authenticate Paper, verify Read-Only, establish a
complete financial snapshot or authorize trading. Operator session/build/settings
are fresh attestations, not cryptographic facts. Modern protobuf dual bootstrap,
unsupported/late callbacks and pending ingress can still produce INCOMPLETE.
The actual TWS session/build/account/Read-Only state remain unobserved. TTY/Python
restrictions are not an OS sandbox against hostile same-user code/automation.

Final developer verification, separate from independent acceptance:

- `uv run --offline --locked --no-sync pytest -q tests/test_ibkr_activation_gate.py`:
  **25 passed**, 1 existing dependency warning.
- Eight IBKR suites plus credential/local-inventory security and pinned/durable/
  fake execution regression: **942 passed**, 63 existing dependency warnings.
- Full `uv run --offline --locked --no-sync pytest -q`: **5355 passed**, 2527
  existing NumPy/exchange_calendars warnings, 176.63 seconds. Full regression was
  justified by the shared Runtime/handshake lease handoff and new entry point.
- `verify_ibkr_activation_gate.py`: **10 passed**, using the actual production
  SDK provisioner, official SDK and controlled fake sockets/human responses.
  Existing official-source suites: handshake **21**, Runtime **7**, Wire **30**
  passed. SDK runs used Python 3.12.16, protobuf 7.36.2, verified SDK 1052.1
  source/setup pins, scrubbed environment, isolated Python, the existing external
  macOS network/credential-denial profile and pre-import socket audit denial.
- Ruff lint passed; Ruff format **210 files** passed; `git diff --check` passed.

All uv commands set PYTHONPATH=src, UV_PROJECT_ENVIRONMENT to the existing main
development venv and UV_CACHE_DIR to a private /tmp cache. No SDK/dependency install
or project dependency/lockfile changes occurred. No real terminal approval flow,
TWS connection, credentials, real account access/query or order operation occurred.
The controlled fixtures are explicitly synthetic. No raw evidence or audit scratch
files are committed. See docs/IBKR_HANDSHAKE_ACTIVATION_GATE_V1.md for the strict
preflight schema, future operator procedure, retained-lease behavior, offline
verification command and remaining runtime limits. Commit locally only; do not
push/PR/merge. Stop for independent Astra High audit. A real handshake still needs
separate explicit authorization. Paper execution and all Live trading remain NO-GO.

## IBKR Paper handshake-only activation V1

Verified exact local/remote main
`edfab63831ae52a0a8235b98e5e2a50e9824d4e2`, clean main and the merged PR #42–46
chain. Reused their implementation/audit evidence and the real-connection preflight.
Created independent `feature/ibkr-paper-handshake-only-v1` at
`/private/tmp/alphaforge-ibkr-handshake-v1`; main, prior documentation/worktrees and
all three original stashes remain unchanged. Independent Astra High acceptance
of this new revision is pending; developer results below are not that acceptance.

Added a dedicated mode in the existing Collector, selected through a small Runtime
construction seam. Valid native connectAck/nextValidId/exact managedAccounts reach
handshake_ready without preparing any summary/position/order request. Direct
application query preparation is denied. Original full-snapshot marker/reducer
requirements and default full acquisition remain unchanged. The new adapter
reuses the actual SDK Wire, Reader/Decoder, CallbackBridge, reducer and lease;
no transport, Collector, financial reducer or execution state machine is duplicated.

The private single-use approval handoff requires explicit operator approval and
fresh UTC operator preflight claims scoped to the complete configuration. It
binds process, handshake-only purpose, one generation, deadline and lease epoch.
The underlying Wire capsule cannot be claimed for full-snapshot acquisition.
Coordinator, SDK operation and final message-ID gates independently prevent data,
market/configuration queries, order/cancel/binding and whatIf operations. Only
protocol hello/startApi and physical disconnect are allowed. No public real issuer,
launcher, CLI or environment activation switch is shipped; tests use a private
controlled-fake issuer. Caller claims, hashes and seals do not authenticate Paper.

The existing framed transport optionally records exact connect-attempt/return and
physical-close attempt/confirmation/failure events in its bounded acquisition trace.
Trace/clock failure cannot prevent physical close. OBSERVED requires supported
handshake evidence, exactly one connection attempt/return, successful recorded
physical close, native SDK shutdown callback, lease release and no faults. Nested
snapshot status remains INCOMPLETE; Paper/Read-Only remain UNKNOWN and execution
authorization false. Failed close conservatively retains the lease. Unexpected,
late, stale-generation/epoch and unsupported protobuf callbacks remain evidence and
cannot yield false observation acceptance. A later query stage needs fresh separate
authorization; there is no reconnect or Live fallback.

Investigated official configuration readback and retained the existing limit:
reqConfigProtoBuf requires negotiated server >=219; readOnlyApi is presence-aware.
Missing/false/true and unsolicited responses are tested without issuing the request.
Configuration reads/updates remain forbidden in this stage. Actual TWS build,
server, Paper account/session and Read-Only configuration remain unobserved.

Final developer verification in the unchanged locked environment:

- `uv run --offline --locked --no-sync pytest -q tests/test_ibkr_handshake.py`:
  **37 passed**, 1 existing dependency warning.
- All seven IBKR suites plus credential/local-inventory security and
  pinned/durable/fake execution regression: **917 passed**, 63 existing warnings.
- Full `uv run --offline --locked --no-sync pytest -q`: **5330 passed**, 2527
  existing NumPy/exchange_calendars dependency warnings, 174.83 seconds. Full
  regression was justified by shared Collector, Runtime, Wire and activation/
  transport changes, and was rerun after final purpose-isolation changes.
- Official staged SDK 1052.1 / Python 3.12.16 / protobuf 7.36.2, verified 235-file
  source/setup hashes: new handshake suite **21 passed**; existing Wire **30**,
  Runtime **7**, Bridge **5** passed. Runs used the existing external macOS
  network/credential-denial profile, scrubbed environment, isolated Python and
  a process socket audit denial installed before SDK import. No real Socket/TWS,
  credential or account access occurred; received payloads were synthetic.
- `uv run --offline --locked --no-sync ruff check .`: passed.
- `uv run --offline --locked --no-sync ruff format --check .`: **203 files** passed.
- `git diff --check`: passed. No SDK install, dependency/lockfile, risk, ledger,
  execution, Alpaca or observation-reducer changes.

All uv invocations set PYTHONPATH=src, use the existing main development venv via
UV_PROJECT_ENVIRONMENT and a private /tmp UV cache. No dependency sync/install
occurred. See docs/IBKR_HANDSHAKE_ONLY_V1.md for exact boundaries, the future
operator checklist, raw-evidence handling, real-world limitations and reproducible
offline SDK command. Commit locally only, with no push/PR/merge. Stop for independent
Astra High audit. IBKR Paper execution and all Live trading remain **NO-GO**.

## IBKR Paper read-only wire adapter V1, 2026-11-11

Verified latest origin/main exactly
`911979e3b03638e3d17e6438a434e3e692f7ffbf` before creating independent branch
`feature/ibkr-paper-readonly-wire-v1` at `/private/tmp/alphaforge-ibkr-wire-v1`.
Main remained clean and all existing documentation, prior worktrees and three
stashes were preserved. This milestone is local implementation and developer
verification only; independent Astra High audit is pending. No push/PR/merge,
real TWS connection, credentials, real account access or order operations occurred.

Stage A GO was limited to a disabled real SDK wire seam with controlled fake
Socket validation. The actual official EClient.connect bytecode, encoders,
EReader and Decoder now have an owned bounded transport path. It supplies complete
writes, one-frame handshake reads without dropping coalesced remainder, negotiated
version validation, bounded queue/pump, original raw acquisition evidence and
physical descriptor fencing. Minimal Runtime changes add protected boundary
construction, truthful dispatch outcomes and one genuine local SDK shutdown
callback. Collector, CallbackBridge, Observation Reducer and client lease logic
are unchanged; no second financial or execution state machine was introduced.

Default construction is inert; public connection/start/context entry remains
blocked. The single-use private handoff binds the complete configuration and
does not ship a real activation issuer or operator evidence. Socket code exists
for future review, but developer tests only supply socket-shaped objects under
both macOS network/credential denial and a Python socket audit denial. SDK code
and injected callables remain trusted, not an OS sandbox. Local clientId leases
exclude cooperating AlphaForge processes only, not unrelated IBKR clients.

Requests retain the original six-operation method/message/size gates. Received
packets must be acquired within the matching completed-write window; decoder
timing cannot launder previously queued data into request provenance. This is
deterministic acquisition correlation, not proof of server causality for callbacks
without reqId. Cleanup, lost ownership, late updates, unsupported callbacks,
remaining bytes at shutdown and actual physical-close failure all prevent false
COMPLETE. Reader failure fences the Socket even without further caller pumping.
SDK utils.decode/OrderDecoder and dispatcher logging are bound to private quiet
globals, with DEBUG-level identity/balance/order redaction verified and official
module globals unchanged. Raw evidence stays private, bounded and out of Git.

Classic callbacks include the handshake, account summary, positions, nonempty
open orders/status/end markers, native errors and disconnect. Missing OrderStatus
remains INCOMPLETE. Normal native protobuf/classic dual dispatch, config callbacks,
unsupported account callbacks, duplicate account declarations and some asynchronous
subscription patterns remain explicit compatibility blockers. API-order query scope
does not establish account-wide exposure. Config readback needs server >=219;
actual protobuf missing/present-false/present-true semantics are verified, but
config queries are not allowed in V1 and no actual TWS build or Read-Only setting
was observed. Paper/Read-Only verification and execution authorization stay false.

Developer verification using the unchanged locked Python 3.12.16 environment:

- `uv run --offline --locked --no-sync pytest -q tests/test_ibkr_wire.py`:
  **18 passed**, 1 dependency warning. Final full-suite coverage includes these.
- Affected suites (all six IBKR files, pinned/durable/fake execution, credential
  security and local inventory security): **880 passed**, 63 dependency warnings.
- `uv run --offline --locked --no-sync pytest -q`: **5293 passed**, 2527 existing
  NumPy/exchange_calendars dependency warnings; final run 178.30 seconds.
- Official staged SDK 1052.1 / protobuf 7.36.2, unchanged 235-file source/setup
  hashes: `verify_ibkr_wire.py` **30 passed**, existing `verify_ibkr_runtime.py`
  **7 passed**, existing `verify_ibkr_callback_bridge.py` **5 passed**. Each ran
  with isolated Python, scrubbed environment, OS network/credential denial and
  process socket audit denial. These are developer tests, not independent audit.
- `uv run --offline --locked --no-sync ruff check .`: passed.
- `uv run --offline --locked --no-sync ruff format --check .`: **199 files** passed.
- `git diff --check`: passed. No SDK, dependency or lockfile changes.

All uv commands set `PYTHONPATH=src`, the existing main development venv through
`UV_PROJECT_ENVIRONMENT`, and a private `/tmp` UV cache; no dependency sync or
network install occurred. See `docs/IBKR_READONLY_WIRE_V1.md` for exact SDK staging,
the network-denied command/profile, resource bounds, native compatibility limits
and evidence required for a separately reviewed first real Paper connection.
IBKR Paper execution and all Live trading remain **NO-GO**. Stop for independent
Astra High audit; developer verification does not grant that audit's approval.

## IBKR Paper read-only runtime integration boundary V1, 2026-11-11

Verified latest origin/main exactly
`b80aa7024bf843f4db835a510114de3792baf6e2` using a read-only remote-ref
query. Created independent `feature/ibkr-paper-readonly-runtime-v1` at
`/private/tmp/alphaforge-ibkr-runtime-v1`. Main was clean; existing documentation,
all three stashes and all prior worktrees were preserved.

Stage A established a defensible offline SDK boundary, not authorization for a
real connection. The actual EClient lifecycle creates Connection, negotiates,
starts EReader, sends startApi then connectAck; nextValidId/managedAccounts alone
cannot authenticate Paper. SDK 1052.1 also exposes reqConfigProtoBuf, requiring
MIN_SERVER_VER_CONFIG=219, and a presence-bearing
ConfigResponse.api.settings.readOnlyApi field. The opt-in verifier asserts missing,
true and explicit-false semantics. This is possible future configuration readback
from an established endpoint, not independent Paper/runtime authentication. No
configuration query or update is allowed here; those callbacks remain INCOMPLETE.
The requested TWS Stable 10.50.1g version and Read-Only setting were not observed.
The documented generic instruction to disable Read-Only is inapplicable and was
not followed. Actual connection remains blocked without invented evidence.

Stage B composes the unchanged Collector/CallbackBridge/Observation Reducer.
The runtime prepares actual supplied EClient method dispatch into an exclusively
bounded memory sink, with independent SDK-method/context and protocol-ID gates.
It calls startApi, the three approved queries, their two subscription cleanups
and disconnect; never connect, run, order/cancel/binding/whatIf or configuration
modification. A prepared Collector request is insufficient: incoming query facts
require an observed matching memory frame. Monotonic deadlines are rechecked at
the outbound boundary, including SDK encoding time. Account/position subscriptions
are cancelled before advancing; outstanding cleanup is attempted on failure or
interruption, then the port is fenced before ownership release. Failed cleanup
and swallowed SDK denial exceptions cannot produce COMPLETE. No native callback,
server acknowledgement, field or orderStatus is invented.

Added canonical per-user, per-client flock ownership across cooperating AlphaForge
processes/worktrees, secure directory/file/inode checks, persistent lock inodes,
fresh random lease epochs, PID/fork fences and idempotent stale release. The leased
client scopes the one native summary reqId. It does not reserve external IBKR
clients or contain hostile same-UID Python code. Library SDK classes and clocks
remain trusted code, not a sandbox. The official-SDK verifier was additionally
run under macOS Seatbelt network denial, a scrubbed environment, isolated Python
and a process socket audit denial installed before SDK imports.

Public runtime reports remain redacted, offline and non-authorizing. COMPLETE
only identifies an immutable initial observation prefix with successful offline
dispatch/cleanup; current session state is invalidated on close. Later callbacks,
expiry or prohibited SDK calls make the current report INCOMPLETE without changing
that history. Paper/Read-Only verification and network/session-open flags are always
false. Real request issuance, cancellation/drain, authenticated Paper identity,
freshness, account-wide exposure and financial/trading readiness are not claimed.
See `IBKR_READONLY_RUNTIME_V1.md` for Stage A findings, exact capabilities,
unsupported real patterns, limits, sandbox profile and first-connection blockers.

Implementation/verification findings were corrected rather than bypassed:
classic SDK OUT constants are IntEnum (protobuf ID addition is int), so only the
protocol message-ID boundary admits native IntEnum as well as exact int; native
account/order/request validation is unchanged. A concurrent create/open ENOENT
reproduced both inside and outside the development sandbox; exclusive creation
plus a separate safe open-existing path resolved the tested race. A test path
comparison was normalized across /tmp and /private/tmp. sandbox_apply initially
failed inside the outer sandbox; explicit escalation launched the more restrictive
network-denied child. Wider source inspection identified configuration readback,
and documentation/tests explicitly avoid claiming that the SDK lacks that field.

Actual final-source verification used the committed lock and existing environment:

```sh
export PYTHONPATH=src
export UV_PROJECT_ENVIRONMENT=/Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv
export UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache
# uv below is /Users/tonyli/.local/bin/uv.
uv run --offline --locked --no-sync pytest -q tests/test_ibkr_runtime.py tests/test_ibkr_runtime_lease.py
uv run --offline --locked --no-sync pytest -q tests/test_ibkr_runtime.py tests/test_ibkr_runtime_lease.py tests/test_ibkr_collector.py tests/test_ibkr_callback_bridge.py tests/test_ibkr_observations.py
uv run --offline --locked --no-sync pytest -q tests/test_ibkr_runtime.py tests/test_ibkr_runtime_lease.py tests/test_ibkr_collector.py tests/test_ibkr_callback_bridge.py tests/test_ibkr_observations.py tests/test_financial_content.py tests/test_readonly_smoke.py tests/test_alpaca_readonly.py tests/test_durable_paper.py tests/test_durable_execution.py tests/test_fake_execution.py tests/test_paper.py tests/test_owner_session.py tests/test_owner_session_safety.py tests/test_evidence_bridge.py tests/test_paper_financial_session.py
uv run --offline --locked --no-sync pytest -q
uv run --offline --locked --no-sync ruff check .
uv run --offline --locked --no-sync ruff format --check .
git diff --check
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-ibkr-runtime-evidence/offline.sb /usr/bin/env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I tools/verify_ibkr_runtime.py --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

- New runtime/lease tests: **86 passed**, one existing warning, 2.12 seconds.
  Includes actual overlapping local processes, process-death lock release, fork
  fences, unsafe filesystem paths, request/callback provenance, timeouts inside
  SDK calls, interruption/failure cleanup, source integrity, replay and redaction.
- All IBKR regression: **428 passed**, one existing warning, 2.20 seconds.
- Affected selection above: **1,563 passed**, 32 existing dependency warnings,
  37.25 seconds. Original Contract A/B, risk, Owner Session and execution gates
  were not modified; their tests remain in the full regression.
- Full Pytest: **5,275 passed**, 2,527 existing NumPy/pandas/calendar deprecation
  warnings, 178.91 seconds. Warnings were not suppressed.
- Real official-SDK verifier under network denial: **7 unittest tests passed**,
  0.041 seconds. Classic and protobuf request encoders, cleanup, native object
  callbacks, decoder dual dispatch, config field presence and forbidden operations
  were asserted. Source hash/import location, Python 3.12.16, SDK 1052.1 and protobuf
  7.36.2 matched the independently validated supplied sources. These are synthetic
  values and memory payloads, not broker observations or TCP request issuance.
- Ruff lint and format checks passed (194 files already formatted); diff checks
  passed. Existing Collector/Bridge/Reducer and tests, Alpaca, risk/execution,
  SDK source, dependencies and uv.lock are unchanged.

No TWS connection, broker credentials, real account access, order action, paid
service or purchase occurred. New spending: USD 0. The first real Paper read-only
socket still requires separate explicit authorization and independent audit, a
reviewed real transport/reader and OS/outbound controls, verified endpoint/process
and Paper runtime identity, enabled Read-Only API, actual version/field-presence
compatibility and proof of request transmission, bounded freshness and cleanup.
No independent audit approval of this adapter is claimed. Commit locally only;
no push, PR or merge. Stop for Astra High audit of the delivered exact HEAD.
**IBKR Paper Execution and all Live Trading remain NO-GO.**

## IBKR Paper read-only collector boundary V1, 2026-11-11

Verified latest origin/main exactly
`5bde838cb88391620df62a4d110db289d1a9fe2f` with a read-only remote-ref
query. Created `feature/ibkr-paper-readonly-collector-v1` at
`/private/tmp/alphaforge-ibkr-collector-v1`. Main was clean; existing documentation,
all three stashes and all prior worktrees were preserved.

The minimum collector uses only a concrete synthetic request recorder, never
EClient, SDK networking or an arbitrary injected transport. It requires explicit
standard IPv4 Paper TWS configuration, an exact native Paper account pin and a
nonzero bounded clientId, allocates process-local owned generations, and waits
for connectAck/nextValidId/managedAccounts before preparing data queries. Summary,
positions and all-open-orders initial acquisition windows are serial and owned;
each query is prepared once. There is no request reuse, reset, reconnect, binding,
whatIf, trading operation or automatic Live fallback. The original audited bridge
captures source evidence first and the original reducer remains the sole account,
order, financial-consistency and native-error authority. A partial fault is never
mistaken for a pending snapshot. Error 1100/1101/1102, closure, late callbacks,
timeouts and evidence loss conservatively invalidate and prepare at most one
synthetic disconnect. No local action fabricates a native closure callback.

Public reports contain fixed diagnostics, counts, request intents and an evidence
digest; full account IDs, original error strings, Policy and raw account-bearing
snapshots are not exposed or logged. Raw evidence stays in private Bridge memory.
Reports explicitly declare synthetic provenance, unverified runtime and api_all
scope, without asserting account-wide exposure, liabilities or trading eligibility.
Protobuf variants, missing orderStatus and other unsupported native patterns remain
INCOMPLETE under the unchanged audited bridge/reducer. See
`IBKR_READONLY_COLLECTOR_V1.md` for API, lifecycle, privacy and remaining barriers.

Official SDK 1052.1 source inspection and actual offline AST assertions confirmed
seven relevant method signatures: connect(host, port, clientId), startApi(),
disconnect(), reqManagedAccts(), reqAccountSummary(reqId, groupName, tags),
reqPositions(), reqAllOpenOrders(). The exact self parameters were also asserted.
connect invokes startApi at line 534 before connectAck at line 535. Explicit
reqManagedAccts is documented FA-only and is unnecessary for the automatic initial
managedAccounts callback. No Testbed or SDK client was executed. Existing
hash-verified official-source runtime/wrapper/decoder validation was also rerun.
No SDK, dependency, lockfile, Alpaca, Contract A/B, Risk Engine, Owner Session or
execution core was changed.

Actual final-source verification used the existing locked runtime, without installs:

```sh
export PYTHONPATH=src
export UV_PROJECT_ENVIRONMENT=/Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv
export UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache
# uv below is /Users/tonyli/.local/bin/uv.
uv run --offline --locked --no-sync pytest -q tests/test_ibkr_collector.py
uv run --offline --locked --no-sync pytest -q tests/test_ibkr_collector.py tests/test_ibkr_callback_bridge.py tests/test_ibkr_observations.py
uv run --offline --locked --no-sync pytest -q tests/test_ibkr_collector.py tests/test_ibkr_callback_bridge.py tests/test_ibkr_observations.py tests/test_financial_content.py tests/test_readonly_smoke.py tests/test_alpaca_readonly.py tests/test_durable_paper.py tests/test_durable_execution.py tests/test_fake_execution.py tests/test_paper.py tests/test_owner_session.py tests/test_owner_session_safety.py tests/test_evidence_bridge.py tests/test_paper_financial_session.py
uv run --offline --locked --no-sync pytest -q
uv run --offline --locked --no-sync python tools/verify_ibkr_callback_bridge.py --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
uv run --offline --locked --no-sync ruff check .
uv run --offline --locked --no-sync ruff format --check .
git diff --check
```

- Collector tests: **90 passed**, one existing warning, 0.70 seconds. Includes
  full frozen-callback replay through fresh collector scheduling and unchanged
  reducer, immutable originals, exact account admission, endpoint restrictions,
  readiness, request ownership, unsupported native patterns, stale generations,
  source bounds, redaction, no socket/trading capability and concurrent ownership.
- All IBKR tests: **342 passed**, one existing warning, 0.68 seconds.
- Affected regression selection above: **1,477 passed**, 32 existing dependency
  deprecation warnings, 35.31 seconds.
- Full Pytest: **5,189 passed**, 2,527 existing NumPy/pandas/calendar deprecation
  warnings, 176.62 seconds. Warnings were not suppressed. Final runs include
  the privacy assertion's combined stdout/stderr capture correction.
- Unchanged official-SDK verifier: **5 unittest tests passed**, 0.014 seconds;
  source/runtime hashes and actual SDK-shaped snapshots/decoder dual dispatch
  verified with Python 3.12.16 / protobuf 7.36.2 and socket audit denial.
- Ruff lint and format check passed (187 files already formatted, including the
  new documentation's Python snippet); diff checks passed.

There was no TWS/IB Gateway connection, real account/credential access, SDK client
construction, order/cancel/binding/whatIf action or spending. New spending: USD 0.
Paper profile/read-only declarations are configuration only, not independently
verified runtime facts. A real adapter, separate connection authorization, exact
runtime identity/configuration, field presence, request provenance, freshness,
loss detection and subscription cleanup remain external barriers before a first
real Paper read-only socket connection. Generation ownership is process-local,
not authenticated cross-process provenance. Changes are committed locally only;
no push, PR or merge. Stop for independent Astra High audit of the new exact HEAD.
No independent approval is claimed. **IBKR Paper Execution and all Live Trading
remain NO-GO.**

## IBKR Paper read-only callback bridge V1, 2026-11-11

Verified remote main exactly
`4e757f476834fa0641865daf8b880f2e8a3126d0` using a read-only remote ref
query. Main was clean. Created the independent
`feature/ibkr-paper-callback-bridge` branch/worktree at
`/private/tmp/alphaforge-ibkr-callback-bridge`; all three existing stashes,
other worktrees and unrelated documentation were preserved.

Added a bounded offline EWrapper callback acquisition/projection boundary which
reuses the audited observation reducer unchanged. It retains frozen original
SDK-shaped fields, native identities, callback arrival sequence and monotonic
receipt times, pins the exact Paper account and one connection generation, and
requires complete consistent supported evidence before publishing a snapshot.
The connecting client ID must be nonzero. nextValidId is source-only evidence,
never execution permission. Unknown/account-bearing callbacks cannot fall through
SDK default no-op hooks. Unsupported real patterns, missing fields/statuses,
contradictory observations, expired requests, disconnects and explicit evidence
loss remain INCOMPLETE. Event count, retained source bytes and source structure
are bounded; a common deadline cannot be restarted by callbacks/request IDs.
An earlier timeout cannot conceal a later evidence-loss finding.

Independently inspected official SDK 1052.1 EWrapper, decoder and client source
and official callback/order documentation. The decoder can emit both protobuf
and classic callbacks. Protobuf bytes/field presence are retained but protobuf
projection is deliberately unsupported, so those real patterns remain INCOMPLETE.
Legitimate openOrder without orderStatus is retained without inventing a status
or weakening the reducer. Declared api_client/api_all scope never becomes an
account-wide exposure assertion. See `IBKR_CALLBACK_BRIDGE_V1.md` for native
signatures, unsupported patterns, reproduction and future connection evidence.

The smallest tested SDK packaging strategy uses a temporary, hash-verified copy
of the previously validated 235 official Python source files with existing Python
3.12.16 / protobuf 7.36.2. The source-manifest and setup.py hashes match prior
validation. No wheel/build/install compatibility is claimed. The opt-in verifier
denies socket audit operations before SDK imports, never imports EClient, checks
all official callback signatures/interception, exercises actual SDK object
snapshots and real decoder dual dispatch, and asserts socket denial. Project-wide
dependencies, pyproject.toml, uv.lock and observations.py are unchanged.

Actual final-source verification, using the existing locked environment via
`PYTHONPATH=src`, `UV_PROJECT_ENVIRONMENT` pointing to main's .venv,
`UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache`, and
`uv run --offline --locked --no-sync`:

- New independent SDK-shaped callback scenarios: 88 tests; focused bridge plus
  original observation tests: **252 passed**, one existing warning, 0.45 seconds.
- Affected bridge/observation/financial-content/read-only/durable-paper/execution
  selection: **797 passed**, three existing warnings, 10.49 seconds.
- Opt-in official-source compatibility verifier: **5 unittest tests passed**,
  0.014 seconds. All callback values are explicitly synthetic, not account data.
- Full Pytest: **5,099 passed**, 2,527 existing NumPy/pandas/calendar deprecation
  warnings, 177.59 seconds. No warnings were suppressed.
- Ruff lint passed; Ruff format check passed for 184 Python files;
  `git diff --check` passed. The initial test collection attempt used pytest's
  reserved parameter name `request`; it was corrected before functional runs.

Changes are for local commit only. No network brokerage connection, credential
or real-account access, query/order/cancel/whatIf/binding action, spending, push,
PR or merge occurred. The verifier's socket allocation attempts were denied;
they are isolation assertions, not real connections. New spending: USD 0.
Paper TWS identity/read-only configuration, real transport/handshake compatibility,
request provenance/overlap, freshness, account-wide coverage and generation
ownership remain unverified. Stop after the local commit for independent Astra
High audit. No independent approval is claimed. **IBKR Paper Execution and all
Live Trading remain NO-GO.**

## IBKR Paper identity guard remediation, 2026-11-11

From exact feature HEAD `2e64a2c93725ffaaf6a768a6b2046aedceb8d549`,
reproduced Astra's original independent suite before modification: three
`DID NOT RAISE` failures for consistently echoed fictional policy accounts
`U1234567`, `1234567`, `LIVE`; 22 other tests passed (one existing dependency
warning, 0.55 seconds). The original independent test file and primary-worktree
audit report/progress edits were preserved.

The minimum production correction admits only a pinned native `DU` plus ASCII
digits account ID within the existing 32-character bound. This is distinct from
IBKR login credentials. Existing exact account comparisons and native order
identity binding are unchanged; policy validation runs before replay/reduce,
including partial traces. No prefix-only account matching, normalization, UUID
mapping, credential lookup, SDK installation or connection was added. Format is
not proof of a real Paper session; runtime verification remains separately
authorized work. Adapter fixture identity changed from the invalid alphabetic
`DUSYNTHETIC` label to fictional `DU1234567`; other pre-existing assertions remain.

After correction, the original three adversarial assertions passed unchanged
(22 deselected, one dependency warning, 0.28 seconds). The focused adapter plus
independent suite copy passed 189 tests (one warning, 0.35 seconds); that copy
changes only the default synthetic account literal to native-format `DU1234567`,
leaving all independent assertions intact. It does not imply that the unchanged
independent suite's old alphabetic positive fixture is still accepted. Additional
cases cover malformed/live/label policy IDs, all account-bearing callbacks,
wrong and additional DU accounts, valid synthetic pins and orderStatus rebinding.
The focused adapter suite passed 164 tests (one warning, 0.37 seconds).
The same broad affected selection used by the audit passed 1,942 tests with
62 existing dependency deprecation warnings in 54.72 seconds. Final-source full
Pytest passed 5,011 tests with 2,527 existing dependency deprecation warnings in
177.20 seconds. Ruff lint and 180-file format check passed; diff check passed.
Tests use the existing locked runtime via `uv run --offline --locked --no-sync`
with worktree `src` explicitly selected through PYTHONPATH. No independent
re-review approval is claimed. New spending is USD 0. All Paper execution and
Live trading remain NO-GO. The four-file fix is committed locally only; no push,
PR or merge. Stop for targeted independent Astra High re-review of the new SHA.

## IBKR SDK validation and offline observation V1, 2026-11-11

Stage A independently validated the supplied SDK 1052.1 source with Python
3.12.16 and the existing protobuf 7.36.2 runtime, matching its exact declared
dependency. In an isolated temporary venv, all 235 Python source copies matched
the supplied official directory, all 200 protobuf modules imported, and real
nonempty scalar and nested protobuf fields survived exact round trips.
A dummy-wrapper EClient remained disconnected. Credential reads and socket
creation were denied; an OS sandbox separately denied network access. Final
SDK verification: seven unittest tests passed in 0.042 seconds. No dependency
was changed. Initial sandbox/harness corrections and the staged-source rather
than wheel-install boundary are recorded in `IBKR_OFFLINE_OBSERVATION_V1.md`.

After the six-test Stage A gate passed, a separate local feature worktree was
created from verified remote main `1b05b3fe3512f6684b70def5ebb0a6a2186796a2`.
The independent immutable adapter reduces synthetic native-identity callback
projections only, requires request-scoped end markers and rejects ambiguous
accounts, stale generations, unsafe duplicates, identity conflicts, inconsistent
order observations and invalid numeric values. Existing exact Decimal validators
and deterministic arithmetic isolation are reused. No SDK dependency, collector,
credentials, TWS connection, risk engine, ledger or execution integration was
introduced. Final adapter coverage comprises 112 synthetic cases, including
pre-acknowledgement connection failures and strict native float field types;
the final affected selection passed 715 tests (three existing dependency
warnings) in 5.99 seconds. Final-source full Pytest passed 4,959 tests with
2,527 NumPy/pandas/calendar deprecation warnings in 178.72 seconds. Ruff lint
passed; format check passed for 180 files; `git diff --check` passed. The
worktree source was explicitly selected through PYTHONPATH while reusing the
unchanged locked runtime. Changes are committed locally only; no push, PR or
merge. No independent audit approval is claimed.
New spending is USD 0. IBKR Paper Execution and all Live Trading remain NO-GO
pending independent Astra High audit.

## U6 — owned Clock receipt-time observation, 2026-11-11

From the exact merged main `c2e7ed4b49226b945eb77b3f577708db4644d11b`,
the separate U6 Clock branch corrects one functional Owned GET gap. The original
synthetic reproduction failed before production changes: the same-session Paper
Clock response at the local wire instant yielded `SessionEvidence.observed_at=None`
and the Readiness `SESSION_TIME` finding. The owned session now derives only a
scoped acquisition-side Session observation from its independently retained
original request/response, nanosecond Broker timestamp, UTC wire bracket and
monotonic acquisition samples. Replay independently reproduces that projection.
The Bridge consumes it through the original owned handle; the original Broker
timestamp string and response bytes remain unchanged.

The positive synthetic case removes `SESSION_TIME` and the corresponding missing
Session-time finding while all non-Session findings remain identical. One-ns
outside-window values, missing/contradictory Clock fields, naive timestamps,
UTC/monotonic rollback, excessive delay, open/early-close boundary crossings,
holiday observations, altered request/response facts, replay mutations and exact
session expiry fail closed or remain UNVERIFIED. The standalone market client and
Quote timestamp path remain UNVERIFIED; no SIP, funding, fee or execution gate is
relaxed. Local UTC accuracy, Broker synchronization and server sampling age are
not established. No Broker request, credential access, real trading database or
order action occurred. Paper Execution remains NO-GO pending independent audit.

Verification in the locked offline environment: the targeted owned-market file
passed 52 tests (60 warnings); the related Owned GET/Market/Readiness/Bridge
selection passed 623 tests (241 warnings); full Pytest passed 4,847 tests
(2,527 warnings) in 179.86 seconds. Ruff lint/format and `git diff --check`
passed. The main worktree's pre-existing documentation edits and untracked
assessment files were preserved outside this branch.

## U6 — scoped order-terms functional remediation, 2026-11-11

The independent Astra High review of `23816311b5abc6a9ea698855cdae890f03fbc5eb`
passed security but failed functional acceptance: valid scoped terms left the
missing Asset currency/increment finding unchanged, while unsupported Market,
GTC, Bracket and extended-hours requests received a positive terms diagnostic.
Before the repair, six focused assertions failed and one missing-evidence control
passed. The repair separates observed Asset identity/eligibility from the narrow
USD order denomination and Paper limit-price rule. Without applicable terms,
missing raw currency/increment remains INDETERMINATE. Applicable terms remove only
that order-level missing finding and explicitly report that the raw Asset fields
remain unobserved; known conflicting Asset values and unrelated prerequisites
continue to block. Unsupported request contracts no longer receive a positive
terms finding. Raw Asset evidence is never modified, and the Bridge continues to
label imported observations IMPORTED_UNVERIFIED. This is an informational
readiness change, not Broker authentication or execution authorization.

After the repair, the original focused reproductions passed; the expanded U6
selection passed 53 tests. The affected Readiness/Bridge/Market/owned-session/
order-HTTP selection passed 833 tests (192 warnings). The complete final-source
locked-environment Pytest run passed 4,826 tests (2,480 warnings) in 173.17
seconds. Ruff lint/format and diff checks passed. No credential, Broker request,
trading database or order action occurred. Paper Execution remains NO-GO,
pending targeted independent Astra High re-review.

## U6 — scoped Paper order-terms compatibility, 2026-11-11

On a separate branch from `4cee522eb90eef27c61796f8b46352e5c4b91201`, added
one optional, strictly typed and expiring `OrderTermsEvidence` for the existing
Readiness/Bridge diagnostic. Its fixed source facts describe the reviewed
versioned Alpaca Trading API documentation, USD equity BUY, simple Limit/DAY,
regular-hours Paper scope and the existing `PaperOrder` price grid. Exact request,
account, Asset ID, symbol and policy binding is checked on every assessment.
The original Asset currency and price-increment observations stay unchanged;
at this initial commit, missing fields kept Readiness INDETERMINATE. The
diagnostic is non-authorizing. Public documentation does not prove a vendor
effective-date token or actual Broker account configuration. The existing SIP,
Clock, U1/U4, risk, Contract A/B,
permit, Kill Switch and SQLite gates remain unchanged. No real Alpaca request,
credential load, trading database or order action was used.

Synthetic verification: 37 targeted U6 tests passed; the directly affected
Readiness/Bridge/Market/owned-session/order-HTTP selection passed 817 tests
(192 dependency warnings). The complete locked-environment Pytest run passed
4,810 tests (2,480 warnings) in 175.34 seconds. `ruff check .`,
`ruff format --check .` and `git diff --check` passed. A positive U6 diagnostic
initially bypassed the existing risk projection; a failing-before regression
identified it and the implementation now records the diagnostic only after risk
evaluation. Four excess-decimal-place examples with trailing zeros also failed
before the U6-specific representation check and pass after the bounded repair.
No live Broker compatibility or independent Astra High PASS is claimed;
the exact commit awaits independent review.

## Milestone 3 — real Paper compatibility closure, 2026-11-10

Closed the first real Paper GET milestone for bounded compatibility only.
Preserved the actual sanitized exit-0 COMPATIBILITY_CHECKED result and exact
runtime source `756e91d0bcba4cdfd557ec9cb756fc828feafb14`; verified tracked tree
`77a6bf940a4b6d046c73487355cff83959101e92` equals the already fetched expected
main `ec4cb74911978b9b06e59b663a8c5378cd245044`. No remote query at closure.
The exact merge SHA was not tested/executed. Successful Account identity/request,
OPEN scope/pagination, Positions, SPY Asset, explicit IEX Quote, Clock and Bridge
checks do not establish financial completeness or execution authority.

Readiness remains BLOCKED with actual findings:
non_atomic_collection_not_accepted, quotation_not_eligible,
required_evidence_missing, session_observation_time_ambiguous,
session_or_deadline_not_eligible. Evidence remains IMPORTED_UNVERIFIED and
authorization/reconciliation/atomicity flags false. Exact request/page/record
counts, Account optional fields, individual Asset currency/increment presence,
nonempty/tied-time pagination and SIP entitlement are not established by the
sanitized output. No schema rejection or HTTP failure was reported.

Updated the report's current-status summary and marked historical preflight
checkpoints/question lists as superseded by the completed collection, preserving
their verified records, original matrix and 116-test evidence. Prior full document
copies were preserved in `/private/tmp/alphaforge-m3-closure-lwssyf1r/`.
This section supersedes pending/NOT_RUN statements in earlier historical entries;
the one-time authorization is consumed and no further Alpaca request is authorized.

The smallest next task is offline U6 evidence applicability/source analysis:
bind authoritative equity currency and broker price-grid semantics to existing
AssetEvidence/mapping/Readiness requirements without inventing fields or defaults.
The report's closure table separates existing code reuse/offline analysis,
provider clarification and changes requiring separate implementation approval
for U6, U4, U2/U3 and unresolved external U1 coverage. No new subsystem or immediate
production correction is recommended. U5/U7 are not reopened.

Closure is limited to these two documents on dedicated local branch
`docs/milestone3-real-paper-get-closure`, based on the already fetched expected
main. No production code/tests/config/lock change, test rerun, additional request,
retry, credential/identity access, database access, raw provider handling,
execution activation, order action, spending, push, PR or merge. Original 116-test
results remain historical evidence only. Paper Execution remains **NO-GO**.
Closure verification passed: original compatibility matrix, 116-test evidence,
actual sanitized GET result and prior progress records preserved; result fields,
39 test-function references, local links, Markdown fences and whitespace checked.
`git diff --check` passed; production source/tests/config/lock have no diff.

## First real Paper GET — IEX compatibility checked, 2026-11-10

Operator confirmed the local credentials originate from the intended Paper
account and selected IEX because SIP entitlement is unconfirmed. Rechecked
source `756e91d0bcba4cdfd557ec9cb756fc828feafb14` and unchanged production files;
tree equivalence to expected `ec4cb74911978b9b06e59b663a8c5378cd245044` remains.
The prior 15-minute assessment expired while awaiting confirmation; an offline
assertion stopped before credential loading/network. Created and fully validated
a new private, Git-ignored assessment, preserving intent/risk/policy except the
previously authorized provider/deadline corrections. Original assessment intact.

Executed exactly one approved existing owned-session compatibility CLI with IEX,
fixed Paper origin, no Activities and no retries/fallback. Exit 0 and actual
COMPATIBILITY_CHECKED: account identity/request, OPEN scope/pagination, positions,
Asset, Quote, Clock and Bridge all PASS. Readiness is BLOCKED, with non-atomic
collection unaccepted, quotation ineligible, required evidence missing, ambiguous
session observation time and ineligible session/deadline. Trading authorization,
reconciliation and atomicity are false. SIP readiness policy and execution gates
unchanged. No actual schema rejection/HTTP failure was reported.

Existing CLI does not expose precise request/page/record counts or Account/Asset
field-presence details. Those remain UNKNOWN; the code-derived k+9 request count
(10–19 bound) is not a measured count. Actual Asset acquisition PASS plus missing
asset readiness evidence does not establish which fields are missing. No extra
call or raw response persistence was used to refine results. Exact invocation,
private assessment hash/deadline and sanitized output are appended to the
[Milestone 3 report](MILESTONE3_COMPATIBILITY_READINESS.md).

The one-time collection authorization has now been exercised. Credentials were
loaded only by the existing approved loader without display/copy/manual inspection.
No production code/tests/config/lock changes, database access, order actions,
execution activation, paid services, push, PR or merge. Prior 116-test evidence
preserved; no tests rerun. U1/U4 remain unresolved; remaining U2/U3/U6 details and
requirements remain explicit. Paper Execution remains **NO-GO**.

## Paper GET preflight remediation — operator context pending, 2026-11-10

Preserved all existing uncommitted Milestone 3 documentation in
`/private/tmp/alphaforge-get-remediation-6dnwi41z/`. Source remains reviewed
`756e91d0bcba4cdfd557ec9cb756fc828feafb14`, tree-equivalent to expected
`ec4cb74911978b9b06e59b663a8c5378cd245044`. No production code/tests changed.

Created a separate Git-ignored assessment under the existing reports/paper local
area using typed models/canonical codec. Original file unchanged. New private
directory/file modes are 0700/0600. Only a 15-minute future deadline and verified
MarketEvidenceClient quote provider were corrected; intent, risk limits and all
other policy constraints (including SIP readiness) were preserved exactly. Full
typed roundtrip and existing CLI parser passed. No financial evidence/approval or
execution authority was manufactured. Path, hashes and deadline are recorded in
the existing Milestone 3 report's remediation section.

Identity loader passed without disclosure; all 87 installed source files match;
41 installed packages are compatible. Repeated default-offline CLI passed as
DRY_RUN/INDETERMINATE with all authorization flags false. Socket-trapped auxiliary
preflight made no network calls. No credentials loaded or tests repeated.

Operator-controlled confirmation that current credentials originate from the
intended Paper account is pending; labels/pin alone cannot establish it. Selected
IEX for conditional compatibility use because SIP entitlement is unconfirmed;
existing SIP readiness policy remains unchanged. No actual quote request made.
Stopped before network access: zero attempted/completed Alpaca requests and no
real GET invocation. U2/U3/U6 real compatibility remains UNKNOWN; U1/U4 unresolved.
No order action, execution activation, database mutation, push, PR, merge or
spending. Paper Execution remains **NO-GO**.

## First authorized Paper GET — preflight blocked, 2026-11-10

Completed offline preflight at `756e91d0bcba4cdfd557ec9cb756fc828feafb14`,
content-equivalent to expected local origin/main `ec4cb74911978b9b06e59b663a8c5378cd245044`.
Preserved both current uncommitted Milestone 3 documents in
`/private/tmp/alphaforge-first-get-preflight-t4tcxe9f/` before editing. Installed
Python 3.12.16 / uv 0.13.7 environment has 41 compatible packages; all 87 imported
package source files match repository source; committed lock unchanged. Existing
default-offline CLI exited 0 with DRY_RUN/INDETERMINATE and no authorization.

Protected local identity pin loads successfully without identity disclosure.
Approved credential loader is available; credential file metadata checked only;
no credentials loaded, copied or displayed. Paper provenance of the current pair
is not independently established. Existing canonical assessment was located and
structurally validated without modification, but its deadline is expired and its
quote provider is `alpaca` instead of required `alpaca-market-data`. No replacement
assessment, deadline, approval, financial evidence or default was manufactured.

Stopped before network access as required. No feed selected, no real GET CLI
invocation and zero attempted/completed Alpaca requests. All actual Account,
Orders, Positions, Asset, Quote and Clock compatibility results remain UNKNOWN /
NOT_RUN. No actual API failure or schema mismatch is claimed. Detailed sanitized
results and minimum operator input corrections are appended to the existing
[Milestone 3 report](MILESTONE3_COMPATIBILITY_READINESS.md).

Original compatibility matrix and 116-test evidence remain intact; no tests
repeated. No source edits, Activities, raw provider data persistence, trading
database access, order actions, push, PR, merge or spending. U1 and U4 completeness
remain unresolved; no execution gate or SIP/fee/asset/funding requirement changed.
Paper Execution remains **NO-GO**.

## Milestone 3 — baseline reconciliation, 2026-11-10

Preserved both uncommitted Milestone 3 documents in
`/private/tmp/alphaforge-m3-reconciliation/` and verified identical before/after
fetch hashes before editing. Initial sandbox fetch was blocked on
`.git/FETCH_HEAD`; approved `git fetch origin` succeeded. Fetched `origin/main`
is the expected `ec4cb74911978b9b06e59b663a8c5378cd245044` (PR #38 merge).
Reviewed HEAD remains `756e91d0bcba4cdfd557ec9cb756fc828feafb14`. Both tracked
trees are `77a6bf940a4b6d046c73487355cff83959101e92`, with no tracked differences
or affected tests. No reset, checkout, stash, discard or commit occurred.

Corrected the report's baseline description and first next action. Original
116-test evidence and the U2/U3/U4/U6 matrix are preserved: those tests ran at the
reviewed SHA, whose source content equals the fetched merge SHA; they were not
run at the exact merge SHA. No tests were repeated and no new results claimed.

Independently rechecked the official US Trading API single-Asset schema:
price_increment is crypto-only; currency is not a guaranteed response property.
Existing mapping preserves absent values as None; Readiness records asset
MISSING/INDETERMINATE (or another higher-priority failure), never READY. The
original selection already includes both missing-field regression cases.

The report now distinguishes official USD quote/order and broker price-precision
contracts from missing Asset fields. They can inform a reviewed scoped policy,
but no supported secondary-source composition currently joins them into owned
Asset evidence. Raw-response replay rejects replacement projections. Positive
readiness would require justified source bindings and, if fields are absent,
separately authorized narrow mapping/provenance changes; discovery needs no code
change. No new architecture or PR is recommended.

Only existing Milestone 3 documentation was edited. No production code, tests,
credentials, `.env`, real Alpaca GET/POST or trading database accessed/changed;
no push, PR, merge or spending. SIP/fees/asset/funding requirements remain intact.
U1 remains unresolved; Paper Execution remains **NO-GO**. The initial review
entry below records the pre-fetch state; this reconciliation supersedes its
baseline limitation. No implementation or collaborator approval is inferred.
Verification: original compatibility matrix, test-evidence section and all prior
progress entries remain byte-for-byte intact; temporary JUnit hash still matches.
Referenced tests, Markdown fences and `git diff --check` passed. Final worktree
changes remain the same two Milestone 3 documentation paths only.

## Milestone 3 — U2/U3/U4/U6 compatibility readiness, 2026-11-10

Reviewed initially clean local HEAD
`756e91d0bcba4cdfd557ec9cb756fc828feafb14`. Requested baseline
`ec4cb74911978b9b06e59b663a8c5378cd245044` is not available locally;
no fetch or remote baseline certification was performed. Findings, exact source
and synthetic-test references, official contracts, blocking classifications and
the bounded future GET acceptance plan are recorded in
[Milestone 3 compatibility readiness](MILESTONE3_COMPATIBILITY_READINESS.md).

Existing implementation is sufficient for fail-closed discovery; no production
change or new PR is recommended. Primary U6 blockers: unknown SIP entitlement,
equity Asset currency/price-increment evidence not guaranteed by its documented
contract, and an unverified broker/local clock basis in the owned collector.
U4 requires explicit six-category policy applicability/approval; Paper regulatory
fee exclusions do not supply a complete zero-fee policy. U2 identity and U3
unfiltered OPEN traversal remain actual-account compatibility questions. Matching
account hashes establish neither account-wide atomicity nor liability coverage.

Focused existing synthetic selection across six files: JUnit records **116
passed, 0 failures/errors/skipped, 1.408 seconds**. Full command, temporary report
hash, environment and unchanged lock hash are in the report. Six relevant imported
modules matched repository source byte-for-byte. Tests used existing offline
guards; no new tests or fixtures. U5/U7 suites were not repeated or their
architecture reopened. Other cited tests were inspected only. Full pytest and
Ruff were not run for this documentation milestone. All 39 distinct referenced
test-function names resolve; Markdown fences and `git diff --check` passed.

Public official Alpaca documentation was browsed. No credentials, `.env`, identity
file contents, real trading database, real Alpaca GET/POST, orders, paid services,
commit, push, PR or merge were accessed/performed. New spending: USD 0. No Phase 2,
implementation, execution or collaborator approval is implied. U1 remains
unresolved and Paper Execution remains **NO-GO**.

## Milestone 2 — documentation delivery, 2026-11-10

Reviewed the acceptance baseline and progress notes for consistency, preserving
the existing Milestone 1 section byte-for-byte (6,872 bytes; SHA-256
`e849fe3062c096f68aa0911aadc11530a2b16f7adebd0a3ef0591e3af136f738`).
Delivery started on `main` at
`3f812d7bcbc4d649ab1ff64a58d24393158a3a03`, with only this modified progress
file and the untracked acceptance document. The documentation delivery branch is
`docs/milestone2-u5-u7-offline-acceptance`; the acceptance run below predates the
delivery commit.

Re-read the existing U5/U7 JUnit reports and matched their eight per-file counts
and totals against the prior actual command outputs: 306 + 496 = **802 passed**,
0 failed/errors/skipped. Report hashes are recorded in the acceptance document.
No unchanged suite was rerun. Clarified that synthetic acknowledged-open success
is covered while positive real admission and financial completion remain absent.
The four classifications remain distinct; passing offline invariants do not
close real U5/U7 or unresolved U1 funding feasibility.

Documentation verification: local links, Markdown fences/tables, all 63 distinct
test-function references, JUnit counts, preserved prior progress, unchanged
source/tests/lockfile, and `git diff --check`. Only
`docs/MILESTONE2_U5_U7_OFFLINE_ACCEPTANCE.md` and `docs/PROGRESS.md` are included.
This delivery authorizes a local documentation commit only, with no push or PR.
No production code/tests/contracts changed; no credentials, real trading database
or real GET/POST accessed. No spending or implementation/execution/release
approval is implied. Paper Execution remains **NO-GO**.

## Milestone 2 — U5/U7 offline acceptance baseline, 2026-11-10

Independently reran the eight requested files at `main` HEAD
`3f812d7bcbc4d649ab1ff64a58d24393158a3a03`, exactly matching the requested
baseline and local `origin/main`. Initial worktree was **not clean**: the existing
uncommitted Milestone 1 entry below was preserved. No remote fetch/tip query,
production/test/contract/architecture modification, installation, commit, push,
PR or merge was performed during that acceptance run. The documentation delivery
commit is recorded separately above.

Full commands, per-file results, inspected function/test references, U5/U7
matrices, lifecycle limits and bounded future acceptance plan:
[Milestone 2 acceptance baseline](MILESTONE2_U5_U7_OFFLINE_ACCEPTANCE.md).

Existing locked environment: uv 0.13.7, Python 3.12.16; offline dry-run resolved
42 packages, checked 41 and would make no changes; dependency check passed.
All 87 imported package Python source files matched repository source byte-for-byte.
Lock SHA-256 remains
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.
The initial sandboxed uv dry-run failed on default cache-lock creation; approved
offline reruns succeeded. No environment or test failure was concealed.

Actual `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`
selections, with temporary JUnit reports under `/private/tmp`:

- Owner Session / safety / pinned execution / local inventory: **306 passed,
  0 failed, 0 errors, 0 skipped in 24.99s**.
- HTTP coordination / guarded traces / durable execution / recovery GET:
  **496 passed, 0 failed, 0 errors, 0 skipped in 25.25s**.
- Total: **802 passed**. Each invocation reported 3 existing
  exchange-calendars/NumPy timedelta deprecation warnings. Existing network,
  credential, `.env` and real transport guards remained intact. Separate helper
  modules imported by these tests were not counted as additional tested files.
  The full suite and Ruff were not run for this documentation-only milestone.

Highest integrated offline lifecycle: one synthetic acknowledged-open fake HTTP
attempt, durable killed/recovery-only restart, retained cash/fee reservations and
rejected old authority. Partial/terminal observations and exact authored cumulative
amounts are retained by lower-level tests; they do not establish financial booking,
settled cash/shares or justified terminal release in the HTTP Owner integration.
`_HTTPAdapter._apply_response()` deliberately preserves financial uncertainty for
fills and canceled/expired/rejected states. Financial uncertainty need not be a
hard protocol quarantine. No guard was removed or execution/fee evidence invented.

U5 production registration/pin/policy lifecycle and real admission handoff remain
unimplemented. U7 authentic execution/fee mapping, canonical financial completion
and durable real lookup/reconciliation remain unimplemented as an integrated path.
Offline preparation can specify these acceptance cases before U1 resolves; no
positive runtime result or independently accepted plan is claimed for them.
U1 authoritative liability-coverage feasibility remains the blocker to Stage 2
implementation authorization. Real GET needs separate authorization; real order
execution/release requires Stage 3 evidence and explicit operator authorization.
Repository Phase 1 limits remain; no Phase 2 approval is inferred.

Paper Execution remains **NO-GO**. No credentials, `.env`, real trading database,
real GET/POST, paid services or orders were accessed. New spending: USD 0.
No collaborator review/approval is implied. This milestone changes documentation
only and does not recommend a PR. `git diff --check` passed. All 63 distinct test
function references in the acceptance document resolve in the eight selected
files, and its local links resolve. Final changed paths are this progress file
and the new acceptance document only.

## Milestone 1 — observable offline execution, 2026-11-10

Tested clean `main` at `3f812d7bcbc4d649ab1ff64a58d24393158a3a03`, matching
the requested baseline and the local `origin/main` ref. No fetch, sync, reset,
production change, dependency installation, commit or PR was necessary. The
remote server's current tip was not queried. Only this progress entry changes
tracked content after verification. No Phase 2 approval is inferred.

Environment: uv 0.13.7, Python 3.12.16, existing `.venv`. Offline locked dry-run
reported 42 resolved packages, 41 checked packages and no changes; installed
dependency compatibility passed. All 87 repository Python source files matched
the imported installed package byte-for-byte. Committed `uv.lock` SHA-256:
`5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.
Existing `OwnerSetup`, synthetic readiness/risk evidence, FakePaperHTTP response
slots and recovery fixtures were available. The fixture clock is explicitly
synthetic: 2026-11-12 16:00 UTC, not the acquisition time or a market observation.

Actual commands from the repository root:

```sh
uv sync --locked --offline --dry-run
uv pip check --python .venv/bin/python
uv run --offline --no-sync python -m pytest \
  -q -s -p no:cacheprovider \
  tests/test_owner_session.py::test_complete_synthetic_session_reuses_one_core
uv run --offline --no-sync python -m pytest -q -p no:cacheprovider \
  tests/test_owner_session.py tests/test_owner_session_safety.py \
  tests/test_http_coordination.py tests/test_order_http.py \
  tests/test_http_response_slots.py tests/test_http_response_snapshots.py \
  tests/test_guarded_handoff.py tests/test_guarded_traces.py \
  tests/test_guarded_markers.py tests/test_pinned_execution.py \
  tests/test_durable_execution.py tests/test_recovery_get.py \
  tests/test_recovery_get_threads.py tests/test_recovery_get_process.py \
  tests/test_transport_attachment_lifecycle.py
uv run --offline --no-sync python /private/tmp/alphaforge-m1.BtE2ot/trace_demo.py \
  > /private/tmp/alphaforge-m1.BtE2ot/trace.txt
```

Results: the requested complete test **1 passed, 3 warnings in 0.76s**; the
15-file safety/recovery selection **1,211 passed, 3 warnings in 75.04s**.
Warnings concern NumPy timedelta deprecation in exchange-calendars. The full
repository suite was not run. Initial uv invocations failed with exit 2 because
the sandbox prevented default cache-lock creation; approved offline reruns
succeeded. The observer initially failed before owner acquisition because macOS
temporary-directory aliases violated the existing canonical-path check. Resolving
the temporary path fixed the observer; its subsequent run exited 0.

Local generated evidence (Git-ignored, no SQLite database retained):
`reports/milestone1/trace_demo.py` and `reports/milestone1/trace.txt`. The observer
invokes the existing complete test with its original assertions intact, enables
its existing network/credential/.env guards, logs successful durable appends and
session transitions, verifies the SQLite hash chain/materialized orders, and
adds an explicit reopen/old-permit-rejection observation. It changes no source
or test file. Observer SHA-256:
`3d599d8b44db511ad9723a88b48753cc8b36a1f50ef0d858636edfc18e248782`.
Reproduce from the repository root with
`uv run --offline --no-sync python reports/milestone1/trace_demo.py`.
Generated identifiers, hashes and in-process object IDs vary between runs.

Observed lifecycle, in actual code order (owner acquisition precedes validation):

| Stage | Actual observation |
| --- | --- |
| Owner acquisition | Pinned exclusive owner, `RECOVERY_ONLY`, exact `FakePaperHTTP`; one core ID throughout validation through dispatch |
| Synthetic risk/readiness | Account revision 2, SPY buy 2, limit USD 100, synthetic USD 2,000 budget; `CURRENT_STATE_VALIDATED` |
| Explicit rearm/challenge | `EXPLICIT_REARM` then `AWAIT_CONFIRMATION`; challenge binds scope, nonce, owner, journal/checkpoint and expiry |
| Synthetic confirmation/permit | Matching synthetic response produces opaque `OneTimePermit`, `AUTHORIZED_ONCE`; no human/operator authentication claim |
| Durable preparation | Journal 7-9: `START(prepare)`, `PREPARED`, `DONE`; authorization 10-11: `START`, `DONE` |
| Single fake submission/response | Dispatch 12-16: `START`, `PREPARED`, `PREPARED`, `BROKER`, `DONE`; exactly one in-memory fake POST, no network POST |
| Result | `CONSUMED`, `COMPLETED`, `BROKER_CONFIRMED` (synthetic only), `ACCEPTED`, `OPEN_ACKNOWLEDGED`; `trading_authorized=false` |
| Reservations/Stop | Cash USD 200, fees USD 1, shares 0; Kill Switch false in successful response, then true on close; journal 17-18 records Stop |
| Durable SQLite | Read-only check after close validates 18 journal rows, hash chain and one materialized order with reservation `(200, 0, 1)` |
| Restart/recovery | Journal 19-20 records restart; `RECOVERY_ONLY`, `INDETERMINATE`, `recovery_required=true`, Kill Switch true; same reservations and acknowledged state |
| Old permit | Rejected after restart; total fake HTTP requests remains one; temporary SQLite removed on exit |

Independent existing regression tests also passed for timeout/malformed response
uncertainty over repeated restarts, duplicate concurrent dispatch, copied/forged/
reused or cross-session permits, Stop/admission races, interrupted durable writes,
hash/marker corruption, transport attachment ownership and actual subprocess
exit/recovery. These support fail-closed behavior within the synthetic contracts;
they do not establish real Broker compatibility or general production safety.

The last demonstrated stage is durable acknowledged-open recovery with retained
reservations and rejected old authority. No completed fill, settled cash,
reservation release, P&L, real market readiness or live/Paper service execution
was demonstrated. Existing lower-level tests include authored fill/partial/cancel
observations, but those are not a filled-and-settled Owner Session workflow.
This milestone reveals no need for a production fix. Authentic Paper evidence
admission, a real execution Owner handoff and real durable execution recovery are
outside this demo and remain unimplemented in this offline Owner contract. The
minimum next action toward the documented Paper V1.0 is to resolve the existing
funding ADR's U1 authoritative liability-coverage feasibility blocker, with
reviewable source evidence. Its current verdict remains NO-GO; synthetic funds
and this demo cannot close U1-U7. That evidence/design review requires no new
execution code. Obtain separate approval before any implementation beyond Phase 1.
`git diff --check` passed; the final tracked diff is this documentation entry only.
No credentials,
`.env`, real API, Paper POST, live order or paid service was used; new spending
was USD 0. Independent review and investor approval are not implied.

## PR #37 task — proposed Paper funding ADR, 2026-11-10

Created documentation branch `docs/pr37-paper-funding-adr` from verified merged
main `bc52abee8a42f4c5b9ab3db456d0631fd7db76ff`. Added
[the proposed Paper funding ADR](ADR_PAPER_EXECUTION_BUDGET_V1.md).
Contract A and Contract B remain unchanged. The candidate
`paper_execution_budget_v1` is isolated simulated-budget semantics, not settled
cash, live/IBKR authorization, a B-report upgrade or an implementation approval.

Architectural feasibility is **NO-GO on currently documented evidence**. The
primary blocker is authoritative complete Paper liability coverage; a small
order budget bounds its own modeled obligation but cannot bound unknown prior
liabilities. The ADR specifies positive prerequisites, fail-closed outcomes,
module reuse, independent rejection criteria and unresolved requirements U1-U7.
Public Alpaca documentation was reviewed; no credential, real account, Alpaca
GET/POST or trading database was accessed. No code, test or dependency changed.
No spending, push, PR creation, merge or execution was authorized or performed.

Verification: documentation consistency checks passed for 19 local links and 34
referenced source symbols, U1-U7 coverage, contract names, Markdown fences,
verdict, exact baseline and the two-file documentation-only scope.
`git diff --check` passed. No test suite was run for this documentation-only
milestone. Independent Astra High design review and human approval remain
outstanding; neither is implied here.

## PR #36 — owned Paper financial observation and Contract B consumer, 2026-11-10

Starting from clean merged main `2318ebb0fd43b195cf232d941e286da5a3c51c66`, the
existing fixed-origin Paper GET client now retains optional exact Decimal account
fields for pending transfers, accrued and pending regulatory fees, intraday net
adjustments, non-marginable buying power and margin multiplier. A bounded recent
`GET /v2/account/activities` traversal uses the existing HTTPS primitive,
response parser, account identity brackets, page hashes and Owned Session replay.
The opt-in `activity_after` scope is at most 24 hours old; it adds no default
network access or automatic retry. Original response bytes, request and UTC/
monotonic receipt intervals stay private and independently cross-checked.

The same session's single-use handle now has an in-process `consume_financial`
consumer that passes its existing Bridge captures to the existing Contract B
assessor. Known positive pending transfers and pending regulatory fees block.
Historical accrued fees, signed net adjustments, empty activity pages, cash and
buying power do not establish complete pending liabilities or settled funds.
Coverage, other liabilities, order obligations, fee policy and local inventory
remain independently required; missing facts stay INDETERMINATE and no simulated
headroom is published. The ordinary Bridge still uses IMPORTED_UNVERIFIED; Contract
A, SIP, SYNTHETIC, Kill Switch, reservations, SQLite and real POST gates are
unchanged. There is no financial CLI mode in this increment. All tests are
synthetic; no real Alpaca request or credential load occurred. Independent Astra
High review and later separately authorized real GET compatibility remain open.

Verification: 29 new synthetic financial-session tests passed; the focused
financial, existing owned/market GET, read-only adapter, spending-cap and Bridge
regression selection passed 618 tests (40 warnings). The complete locked-environment
Pytest run passed 4,740 tests (2,478 dependency warnings) in 175.51 seconds.
`ruff check .`, `ruff format --check .` and `git diff --check` passed. No real
network request, credentials, trading database or Broker account was used.

Targeted independent audit remediation on the same feature branch: before the
repair, coordinated changes to the activity request and its aliased original
record were accepted; coordinated parser-tick and observation time shifts were
accepted; an activity created outside the requested window and reversed page
ordering were accepted; low Decimal context precision rounded `-123.456789` to
`-123`, and unary negation collapsed `-0.00` to positive zero. Each was reproduced
with synthetic inputs before code changes. After repair, the first three classes
reject safely and signed parsing preserves supported exact values. The earlier
version still rejected valid negative zero; that is corrected below. Out-of-domain
scales and bounds remain rejected.

A subsequent targeted review found three Medium issues in that repair. The
activity traversal cleared its last known `created_at` when a record omitted the
field; microsecond `datetime` comparisons lost original nanosecond ordering and
boundary precision; signed monetary parsing rejected valid negative zero. The
bounded follow-up keeps the last known creation-time reference across missing
records, compares raw validated timestamps with `timestamp_ns()` at the existing
exclusive `after`/`until` bounds, and preserves signed Decimal zero exactly.
Missing creation timestamps still do not prove ordering or liability coverage.
Original request and clock binding, financial admission, and execution gates are
unchanged. This follow-up awaits independent Astra High re-review.

Before this follow-up, focused synthetic reproductions showed both same-page and
cross-page known/missing/known order inversions accepted, a one-nanosecond-after
`after` record rejected, and three valid signed-zero forms rejected. After the
repair, the financial-session tests passed 62 cases; the related owned-session,
read-only, spending-cap and Bridge selection passed 651 tests (40 warnings).
The complete locked-environment Pytest run passed 4,773 tests (2,478 dependency
warnings) in 173.91 seconds. Ruff lint/format and diff checks passed. These are
developer results, not independent acceptance or live Broker compatibility.

The owned session now retains detached immutable request facts (method, fixed
Paper origin, path, canonical query, activity window and cursor), original status
and bytes, and independent UTC/monotonic parser-clock samples. Replay compares
candidate requests and observations to those acquisition facts. Account Activities
queries now specify both `after` and `until`; known `created_at` values must be
inside the window and in descending order across pages. Missing `created_at`
cannot be reconstructed from a settlement date or fill event time. Such records
remain historical observations with Contract B coverage unverified. Page-token
progression and short-page termination require separate real Paper compatibility
evidence; they never establish current or future liability completeness.

Post-repair verification: 38 synthetic financial-session tests passed; the
focused financial/owned-market/read-only/spending-cap/Bridge selection passed
627 tests (40 warnings); final full Pytest passed 4,749 tests (2,478 warnings)
in 174.34 seconds. `ruff check .`, `ruff format --check .` and `git diff --check`
passed. No credentials, Alpaca request, actual trading database or POST was used.
The repair is pending independent Astra High re-review; developer verification
alone is not audit acceptance.

## PR #35 — owned Asset, Quote and Clock evidence integration, 2026-11-10

The existing `SingleMacPaperGETSession` now optionally collects the assessment
symbol's Asset, explicitly selected-feed latest Quote and Paper Clock after the
account/OPEN orders/positions capture. It retains original successful bytes,
request/status and UTC/monotonic intervals under the same one-use handle, replays
all three through MarketEvidenceClient and passes the resulting evidence directly
to the existing Evidence Bridge. The old account-only owned mode is preserved.
The compatibility CLI accepts the explicit combined selection while defaulting to
OFFLINE. Synthetic tests trap network, credentials, storage and execution effects.

IMPORTED_UNVERIFIED remains unverified; clock basis stays UNVERIFIED and IEX cannot
satisfy SIP readiness. Fees, funds and local evidence remain missing. No new POST,
permit, financial or journal behavior is introduced. Independent security review
and separately authorized real GET validation remain external gates.
The targeted Astra review found two Medium consistency gaps: a market receipt
could be changed together with its derived projection, and candidate receipt
times could be changed together with candidate acquisition times. Before repair,
both synthetic reproductions were accepted; after repair, both reject consumption.
The session now retains a separate immutable tuple of acquisition-time request,
host/path/query, status, original bytes and UTC/monotonic samples, plus independent
market parser clock samples. Replay checks these facts against receipts, projections
and their evidence stamps before Bridge consumption. The CLI owned-session help
now describes both supported modes. This does not protect against arbitrary
malicious same-process Python code or authenticate the Broker.

Verification after repair: 31 owned-market tests passed; 661 focused
owned/market/Bridge/Readiness tests passed; full Pytest regression 4,710 passed
(2,474 dependency warnings); Ruff lint and format checks passed; `git diff --check`
passed. All tests used synthetic responses and no actual Alpaca request.

## PR #34 — targeted receipt-interval cross-check repair, 2026-11-10

Verified clean branch `feature/single-mac-paper-get-session` at independently
audited baseline `7b2386b354c765a19d4293bc1a95dffb67da5361`. This targets only the
reported non-blocking Low: receipt UTC/monotonic fields were retained but not
cross-checked by replay. New independent approval is pending targeted Astra review.

Before editing production code, four synthetic probes changed started_at,
completed_at, started_ns and completed_ns within otherwise plausible bounds.
Every old consumption returned an INDETERMINATE report instead of rejecting the
modified record: **4 failed** regression cases, 0.70s. After repair the same four
cases rejected with ReadOnlyError: **4 passed**, 0.64s. No actual Broker or credential
was accessed; acquisition uses deterministic 10 ms synthetic response intervals.

Minimal source change stays in live_get_session.py. Existing _ticks retains the
parser's UTC clock sequence, not each GET's monotonic endpoints. The session now
also retains the already captured immutable start/end sample triples and a detached
original request snapshot, independently of _Receipt's projected fields. Replay
requires equal record counts, exact supported record/request/time/integer types,
bounded nonnegative monotonic samples, valid UTC/monotonic ordering and exact
receipt interval equality against those original capture values. The actual replay
request, receipt request and original capture request must agree at the same cursor.
All checks precede returning response bytes to the reused parser; _verify still
requires complete receipt/clock consumption before Bridge invocation or handle
publication. Revocation/failure/close discard the additional transient facts too.

This is no new Collector, registry, persistent authority, digest/signature scheme,
public model or credential mechanism. All request parsing, account checks, OPEN
pagination, lifecycle and terminal timing behavior remain. No changes to CLI,
Readiness, financial/risk controls, reservations, Owner Session, Permit, Kill Switch,
SQLite, POST admission, trust kinds or historical execution gates. Existing tests
and assertions were not modified. Public reports remain non-authorizing/unverified.

Added 38 targeted tests in test_live_get_intervals.py: original four validly bounded
mutations; string/tuple/bool/None/naive/negative/future/overflow substitutions;
coordinated interval shifts; missing/extra/swapped/malformed original capture records;
impossible sample order and changed request association; detached request snapshots;
valid increasing intervals; cleanup; and rejection before Bridge or publication.
All use the existing synthetic session fixtures and side-effect traps.

Actual environment: existing locked Python **3.12.16**, Ruff **0.17.4**, with no
dependency/PYTHONPATH changes. Same pytest environment prefix as the session entry
below, interpreter `/private/tmp/alphaforge-pr25-ci.iRdKSR/bin/python`, pytest
`-q -p no:cacheprovider`:

- Before/after original probes additionally used -s and the initial four cases only.
- Focused also used -x, with tests/test_live_get_intervals.py,
  tests/test_live_get_session.py and tests/test_get_compatibility.py:
  **158 passed**, 1 dependency warning, 1.22s.
- Related uses the exact 19-path regression listed in the session entry below,
  prefixed with tests/test_live_get_intervals.py:
  **2097 passed**, 232 dependency warnings, 75.34s.
- Full: same environment prefix plus
  `UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR`
  and `UV_CACHE_DIR=/tmp/alphaforge-uv-cache`, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4679 passed**, 2460 dependency warnings, 166.56s. Warnings were not suppressed.
- Ruff lint and format checks passed (**169 files already formatted**), as did
  `git diff --check`.

Remaining limits are unchanged: independently retained in-process facts are not
external Broker authentication and do not defend against malicious Python rewriting
both the receipt and its private originals. No real GET or credential access was
needed. Astra High retest should focus on exact interval/type/bounds/request
association, complete replay consumption, pre-Bridge/publication rejection and
unchanged positive acquisition/lifecycle semantics. Local commit only; no push,
PR creation or trading activation.

## Single-Mac live-scoped Paper GET session, 2026-11-10

Verified clean local main/HEAD/origin/main at
`dc8cca2d50ef2e8d0e04a830fd7527d6b81421f9`; created branch
`feature/single-mac-paper-get-session`. No cancelled PR #34 transport files were
restored. This implements the bounded in-process architecture decision for Tony,
one trusted Mac, one Paper account and one active execution process. Runtime/Python
and OS TLS trust are trusted; malicious same-process code/compromised OS are excluded.
No new independent Astra approval is claimed for this increment.

New live_get_session.py owns the exact existing PaperHTTPTransport and
AlpacaPaperReadOnly. Only explicit GET consent enables collection; default session
and CLI invocation remain offline. No public transport/client/response/source/hash
injection or authenticated EvidenceKind exists. Strictly validated config, actual
credential values and request/policy are detached into session-local state.

The session captures actual account, unfiltered OPEN orders and positions through
the existing GET clients, including their account brackets and exhausted pagination.
Private receipts retain exact successful bytes/status/request and UTC/monotonic
intervals; error bodies are discarded. A pure private replay through the same
existing parsers reconstructs the expected RemoteSnapshot, consumes exactly the
retained requests/client clock samples, and checks original observations/brackets.
This is not another GET, JSON parser, Readiness engine or durable state machine.

The one new capability is direct source ownership at the consumer: collect() issues
an opaque object-identity handle and consume(handle) invokes Evidence Bridge from
the session's private capture. External/reconstructed reports, copied handles and
caller hashes cannot recreate it. One collection and one consumption are
irreversible. PID/exact live Thread checks reuse PR #33; expiry, rollback, local
revocation/close, interruption, context mismatch, fork and later sessions cannot
restore consumed/revoked ownership. All report construction/replay/Bridge/context
hash work precedes the final clock/lifecycle publication/consumption gate.

Concrete production consumer: get_compatibility.main now has an optional
--owned-session branch requiring existing --allow-paper-get, fixed --paper-host,
identity pin and assessment checks before the approved credential loader. It calls
the session's collect/consume and closes it in finally. The existing helper and
optional market path are unchanged; combining owned-session with market acquisition
is rejected before credentials. Public report schemas are unchanged. Bridge receives
IMPORTED_UNVERIFIED and absent market/fee/funds/local evidence remains absent. No
authenticated=True, new trust kind, financial completeness or execution permission.

Before: CLI -> externally held GET client -> captures -> Bridge -> diagnostics.
After (explicit owned selection): CLI -> owned real GET client -> private raw
association -> identity handle -> direct replay/Bridge consumer -> same diagnostic
schema. No real Broker call occurred in development. Tests monkeypatch the trusted
transport method with synthetic responses while real sockets/loaders/storage/order
and permit operations are trapped. They cannot prove actual Broker authentication.

Added 60 tests without modifying existing tests: offline/opt-in and concrete CLI
consumer; exact OPEN scope, successful private raw retention and cursor exhaustion;
partial/failed/contradictory acquisition; actual imported report and copied handle
rejection; detached caller inputs; changed credentials/account/policy/raw evidence;
revocation/exact expiry/UTC and monotonic rollback; delayed replay/Bridge/hash work;
interruption; resource caps; active/exited threads; actual fork/fresh child session;
copy/deepcopy/pickle rejection; redaction and non-authorizing Bridge output.
Final clock review added an opening-sample delay regression: the monotonic origin
is captured before UTC sampling, so time spent obtaining the opening sample also
consumes the lifetime. Final source is fully rerun after that bounded correction.

Scope remains read-only and non-durable: no SQLite, account balance import, reservation,
risk, permit, Owner Session, Kill Switch, journal/recovery, Contract A/B, SIP/SYNTHETIC,
real order transport or historical admission changes. Credentials are not silently
reloaded; local context replacement requires revoke/close plus a new session.
No instant remote revocation knowledge or cross-system atomicity is claimed.

Actual environment: existing locked Python **3.12.16**, Ruff **0.17.4**, environment
`/private/tmp/alphaforge-pr25-ci.iRdKSR`; no dependency changes or PYTHONPATH workaround.
Pytest environment/flags:

```sh
env -u PYTHONPATH -u PYTHONHOME PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  MPLBACKEND=Agg MPLCONFIGDIR=/tmp/alphaforge-matplotlib TZ=UTC \
  /private/tmp/alphaforge-pr25-ci.iRdKSR/bin/python -m pytest -q -p no:cacheprovider
```

- Focused (also -x): tests/test_live_get_session.py and tests/test_get_compatibility.py:
  **120 passed**, 1 dependency warning, 1.16s.
- Related: **2059 passed**, 232 dependency warnings, 74.74s, with these exact paths:

```text
tests/test_live_get_session.py tests/test_get_compatibility.py tests/test_alpaca_readonly.py
tests/test_controlled_get.py tests/test_get_provenance.py tests/test_recovery_get.py
tests/test_recovery_get_process.py tests/test_recovery_get_threads.py tests/test_evidence_bridge.py
tests/test_readiness.py tests/test_financial_evidence.py tests/test_financial_trust.py
tests/test_owner_session.py tests/test_owner_session_safety.py tests/test_http_coordination.py
tests/test_guarded_traces.py tests/test_durable_execution.py tests/test_coordination.py
tests/test_paper_spending_cap.py
```

- Final full regression: same environment prefix plus
  `UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR`
  and `UV_CACHE_DIR=/tmp/alphaforge-uv-cache`, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4641 passed**, 2460 dependency warnings, 164.97s. Warnings were not suppressed.

Ruff lint/format and git diff checks passed; **168 files already formatted**.
Resource, lifetime, threading, non-atomicity and future live-GET authorization limits
are documented in PAPER_TRADING.md, linked from the execution/provenance designs.
Independent Astra High should challenge the actual CLI-to-owned-consumer path,
transport/request/raw association, public source-substitution attempts, terminal
time/lifecycle gates, preserved financial/trading boundaries and fixture-vs-Broker
claims. Local commit only; no push, PR creation, merge, actual credential access or
Alpaca GET/POST.

## PR #32 — recovery GET thread-instance lifecycle repair, 2026-11-10

Verified clean main, local HEAD, origin/main and merge base at
`a70c164a80eb8cdb5ccd852bd8658734842aec4e`; created independent branch
`feature/pr32-recovery-get-thread-lifecycle`. This is a bounded local repair for
the PR #31 Low tracked by Issue #32, pending independent Astra re-review. No new
independent audit approval or authenticated Broker evidence is claimed.

Before editing production code, two real-worker probes reproduced the weakness
with distinct Thread objects and an equal numeric-ID seam in recovery_get only
(threading internals remained unchanged). Both OBSERVED_UNVERIFIED and NOT_FOUND
reports returned currentness=True from a later thread after the owner exited.
Actual OS/Python identifiers also reused in that run: 6153646080 for both workers.
The two regression tests failed before repair (0.60s). After repair the same probes
returned False for both reports (0.33s), with distinct objects and actual reused
identifier 6178729984. Tests do not depend on obtaining real identifier reuse.

Only recovery_get.py changes production behavior. The collector retains the actual
originating Thread object, not a numeric ident. Ownership requires object identity,
supported runtime type and is_alive(), with PID checks first at operational gates.
Exact standard Thread instances and the real main-thread singleton are supported;
dummy/foreign threads and custom subclasses reject before context copying/clocks.
Constructor completion, collect/is_current/revoke, injected clock returns,
reconstruction, final publication and cleanup all check the same ownership rule.
Foreign contexts never clear the original owner's in-flight state. Ordinary
same-owner failure cleanup, single-use consumption and existing failure outcomes
remain unchanged. No new locks, thread token, registry, authority or journal format.

Added 27 permanent tests in test_recovery_get_threads.py without modifying existing
tests: original successful/404 reproductions; active cross-thread use with equal
numeric IDs; exited/uncollected owners; four sequential later lifetimes; explicit
new-thread collection; same-object-but-dead liveness rejection; main/worker use,
revocation and expiry; custom/unsupported contexts; an actual foreign DummyThread
in an isolated process; caller-token rejection; owner changes at construction,
sampling, validation/publication and cleanup; clock/publication exceptions and
interruptions; and attempted revocation from a clock callback's other worker.
Queue/Event synchronization and bounded joins/subprocess cleanup avoid ID-reuse
timing dependence and unbounded workers. Existing real-fork, fresh-child, collector
copy/deepcopy/pickle, evidence tampering and non-authority regressions remain intact.

No source change to provenance models/admission, request/response parsing, source
trust, account/order binding, durable execution, SQLite, reservations, risk, permits,
Kill Switch, real transport or historical gates. AUTHORITY_UNAVAILABLE, UNVERIFIED
and all permanently false authentication/authorization flags remain. New lifecycle
tests use synthetic fixtures with network/credential/.env/SQLite/permit/submission
traps. Existing regression suites also use synthetic temporary databases. No broker
credentials, real GET/POST or actual transaction database was accessed.

Actual environment: existing locked Python **3.12.16**, Ruff **0.17.4** and
`/private/tmp/alphaforge-pr25-ci.iRdKSR`; no dependency changes or PYTHONPATH workaround.
All pytest commands use this environment prefix and flags:

```sh
env -u PYTHONPATH -u PYTHONHOME PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  MPLBACKEND=Agg MPLCONFIGDIR=/tmp/alphaforge-matplotlib TZ=UTC \
  /private/tmp/alphaforge-pr25-ci.iRdKSR/bin/python -m pytest -q -p no:cacheprovider
```

- Original two probes also used `-s`, with only the initial two cases in
  tests/test_recovery_get_threads.py: **2 failed** before, **2 passed** after.
- Focused also used `-x`, with tests/test_recovery_get_threads.py,
  tests/test_recovery_get.py, tests/test_recovery_get_process.py and
  tests/test_get_provenance.py: **290 passed**, 3 dependency warnings, 11.83s.
- Relevant: **2169 passed**, 338 dependency warnings, 76.38s; the same exact
  18-path relevant regression from the PR #31 entry below, prefixed with
  tests/test_recovery_get_threads.py.
- Full: same environment prefix plus
  `UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR`
  and `UV_CACHE_DIR=/tmp/alphaforge-uv-cache`, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4581 passed**, 2460 dependency warnings, 166.98s. Warnings were not suppressed.
- `ruff check .`, `ruff format --check .` and `git diff --check` passed;
  **166 files already formatted**. Existing assertions and tests are unchanged.

The strong Thread reference retains identity until collector disposal; it is not
an external authority, cross-process ownership/revocation service or defense against
malicious private-state/threading-runtime mutation. Thread subclasses and foreign
runtime contexts remain unsupported. The repair does not authenticate Alpaca and
does not implement the future protected collector. Independent review should focus
on equal-ID different-object rejection, creator-thread liveness, dummy contexts,
publication/cleanup ordering and preservation of fork/non-authority boundaries.
Local commit only; no push, PR creation, merge or GitHub issue closure.

## PR #31 — default-deny Paper GET provenance admission, 2026-11-10

Verified local main, origin/main and GitHub main at
`f33f2864eeb8e7e6e92c92faa41470806a0af5b9`, clean worktree and merged PR #30 with
exact head `9065cd2a85d405d6fbbc331d24021e358e90f74b`. Created independent branch
`feature/pr31-paper-get-provenance` from that baseline. This increment has developer
verification only; no independent Astra PASS is claimed for the new implementation.

Added two isolated modules: get_provenance_models.py and get_provenance.py.
DeclaredGETRegistration v1 is explicitly caller-controlled. It reuses the complete
existing RecoveryLookupContext for exact Paper account, credential label/generation,
session/time limits, request/order and local owner/database/journal binding.
The new assessment reuses PR #30's strict report validation and original collector's
private-response reconstruction/currentness, never a new parser or collection.

Valid imported data or data without the original collector remains UNVERIFIED.
A successful original synthetic collector recheck yields AUTHORITY_UNAVAILABLE:
there is no protected issuer, credential/session authority, independent revocation
source or authenticated-provenance success path. All diagnostics permanently expose
authenticated/trading_authorized/retry_authorized/durably_confirmed=false. No READY,
MATCHED, financial report or existing controlled bundle can be promoted by this API.
Its scope is one client-order-ID lookup, never complete account inventory.

Malformed models/endpoint/types, context substitutions, stale/rollback evidence,
unknown/revoked declarations and a changed process reject fail-closed. A final OS
PID check follows assessment construction. Original fork-safe collector behavior
remains intact. Copies remain data; without the original collector, hashes do not
prove issuance. Replaying stale ACTIVE claims cannot establish real revocation:
even a matching offline receipt still stops at unavailable authority. No result
is a reusable currentness/authentication certificate or execution capability.

Added 102 synthetic adversarial tests without modifying existing tests. They cover
fabricated issuer/source labels, authority/credential/transport injection attempts,
changed credential/session/account/order/owner/journal context, local/declared
revocation, exact expiry, clock rollback, nested type substitutions, changed raw
bytes/account with recomputed digest, report copies/new collectors, 404/timeout,
malformed/incomplete responses, interruption, actual parent/child reuse and a fork
during assessment. Tests trap network, credential loading/.env, SQLite/durable open,
real wire/POST, Owner Session/rearm/permit creation and core submission. No broker,
credential, real trading database or actual order was accessed.

Documented the three separate trust levels and future protected runtime dependency
in PAPER_GET_PROVENANCE.md and linked it from PAPER_EXECUTION_DESIGN.md. The scope
stops at this safe default-deny interface. No authority registry/service, IPC/signing
scheme, credential deployment, new collector, durable recovery, journal/schema,
reservation/risk/financial/authorization changes or real GET/POST activation.
Contract A/B, SYNTHETIC, SIP, Kill Switch, Owner Session, One-Time Permit, pinned
writer, Stop/Handoff, disabled HTTP and historical execution gates are unchanged.

Actual environment: existing locked Python **3.12.16**, Ruff **0.17.4**, using
`/private/tmp/alphaforge-pr25-ci.iRdKSR`; no dependency or PYTHONPATH workaround.
Pytest uses this exact environment prefix and flags:

```sh
env -u PYTHONPATH -u PYTHONHOME PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  MPLBACKEND=Agg MPLCONFIGDIR=/tmp/alphaforge-matplotlib TZ=UTC \
  /private/tmp/alphaforge-pr25-ci.iRdKSR/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_get_provenance.py
```

- Focused (also `-x`): **102 passed**, 1 dependency warning, 1.75s.
- Related: **2142 passed**, 338 dependency warnings, 75.91s; same interpreter,
  environment and flags with these exact paths:

```text
tests/test_get_provenance.py tests/test_recovery_get.py tests/test_recovery_get_process.py
tests/test_controlled_get.py tests/test_alpaca_readonly.py tests/test_get_compatibility.py
tests/test_market_evidence.py tests/test_evidence_bridge.py tests/test_readiness.py
tests/test_financial_evidence.py tests/test_financial_trust.py tests/test_owner_session.py
tests/test_owner_session_safety.py tests/test_http_coordination.py tests/test_guarded_traces.py
tests/test_durable_execution.py tests/test_coordination.py tests/test_paper_spending_cap.py
```

- Full: same environment prefix plus
  `UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR`
  and `UV_CACHE_DIR=/tmp/alphaforge-uv-cache`, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4554 passed**, 2460 dependency warnings, 165.23s. No warnings were suppressed.
- `ruff check .` and `ruff format --check .` passed; **165 files already formatted**.
  `git diff --check` passed. Existing tests were not deleted, skipped or weakened;
  only actual fork-specific tests have the existing platform-availability skip.

Independent Astra High review should challenge false authority, raw/nested report
mutations, copied/replayed declarations and stale revocation claims, actual fork
boundaries and whether diagnostic serialization could be mistaken for permission.
Protected credential/source binding, authoritative revocation and real authenticated
acquisition remain external prerequisites, not proven by offline test counts.
Local commit only; no push, PR creation, merge or real Paper execution authorization.

## PR #30 — fork-safe recovery GET currentness repair, 2026-11-10

Verified clean branch `feature/pr30-offline-recovery-get` at audited
`91f26e31e3b5faf5a3d4ee9e28ddba632857e60e`; local main/origin/main and merge base
remain `805aa1f2a7ce678c02dd44de728286e9fcef267d`. This is a targeted developer
repair of the reported process-boundary Medium, pending independent Astra re-review.
No new independent PASS or execution authorization is claimed.

Before editing production code, two independent real-fork probes reproduced child
currentness=True for both OBSERVED_UNVERIFIED and NOT_FOUND reports. Parent/child
PIDs were 98473/98474 and 98475/98484, with equal inherited thread identities.
The same probes after repair returned child currentness=False and parent
currentness=True (98518/98519 and 98520/98533). Both original tests failed before
repair and passed afterward; no broker request or actual trading database was used.

Only recovery_get.py changes production behavior: capture the actual OS PID at
construction, reject inherited process use before collection/currentness, check
process identity around clocks and before reconstruction/final publication, and
reject collector cloning/serialization. An observed process change produces
INVALID/no retained collection proof or currentness=False, never implicit
recollection or a newly adopted PID. Local revoke also rejects an inherited
collector. Reports remain transferable unverified data; a fresh child collector
cannot revive a parent's report. Parent state is unaffected by child exits/revoke
attempts. No new input/report fields, journal format, durable registry or authority.

Added 28 permanent tests in test_recovery_get_process.py without changing existing
tests: both original outcomes; fork before collection; fresh child initialization;
three successive forks; expiry/revocation/context/tampering; actual forks in clock,
context-validation and report-construction paths; collector copy/pickle rejection;
and rejection of caller-supplied process identity. The 22 fork-specific cases run
in isolated single-threaded subprocesses with bounded pipe/exit cleanup; only those
cases skip where os.fork is unavailable. Network/credential/.env/SQLite/POST traps
remain active. No schema, reservation, risk, Stop/Handoff, permit, Kill Switch,
SIP/SYNTHETIC, broker transport or historical admission changes.

Actual environment: existing locked Python **3.12.16**, Ruff **0.17.4**, using
`/private/tmp/alphaforge-pr25-ci.iRdKSR`; no dependency changes. Pytest commands use
the environment and flags documented in the original PR #30 entry below.

- Original probes: `python -m pytest -q -s -p no:cacheprovider
  tests/test_recovery_get_process.py` before adding the remaining cases:
  **2 failed** before (1.04s), **2 passed** after (1.06s).
- Focused: `python -m pytest -xq -p no:cacheprovider
  tests/test_recovery_get_process.py tests/test_recovery_get.py`:
  **161 passed**, 3 dependency warnings, 9.49s.
- Relevant: same exact 22-path regression listed below plus
  `tests/test_recovery_get_process.py`: **2276 passed**, 231 dependency warnings,
  90.91s. No warnings were suppressed.
- Full: same environment prefix plus
  `UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR`
  and `UV_CACHE_DIR=/tmp/alphaforge-uv-cache`, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4452 passed**, 2460 dependency warnings, 164.00s.
- Ruff lint: `ruff check .` passed; format: `ruff format --check .` passed,
  **161 files already formatted**. `git diff --check` passed.

The local PID gate is not a process supervisor, cross-process execution ownership,
cross-process revocation service or protection against malicious private Python
mutation. It checks the originating process at publication/currentness; it does
not grant continuing freshness after return. Real GET/POST, provenance, durable
admission and execution remain outside this offline repair. Local commit only;
no push, PR creation or merge.

## PR #30 — offline controlled order-recovery GET, 2026-11-10

Verified clean local main/origin/main and GitHub main at
`805aa1f2a7ce678c02dd44de728286e9fcef267d`. GitHub PR #29 is merged at that commit
(2026-11-10T07:51:47Z), with audited head
`b179b49de0f633ed5e4875b0c89af819f5b587e1`. Created independent branch
`feature/pr30-offline-recovery-get` from the verified main. No new independent
audit approval is claimed for this implementation.

Added recovery_get_models and recovery_get only. Versioned, strict, immutable
RecoveryLookupContext/RecoveryGETResponse/RecoveryLookupReport bind one explicit
synthetic lookup to account, canonical PaperOrder/client ID, optional broker ID,
credential-context/session epochs and time bounds, full database/path, local order,
owner epoch, journal head/sequence, checkpoint revision/hash and account revision.
The path is lexical metadata only, never resolved/read to reconstruct facts.

ControlledRecoveryGET defaults to OFFLINE and is single-thread/one-attempt, with
local irreversible revoke and no shared locks. It owns detached input snapshots
and uses only an internally constructed one-response SyntheticOrderHTTP and the
existing PaperOrderHTTPClient.lookup parser/protocol. No new endpoint/order parser,
ledger, persistence, financial admission or durable recovery state machine.
An additional mandatory response account_id check prevents inference from requested
client ID or dummy credential context. Matching fields produce only
OBSERVED_UNVERIFIED; 404 is NOT_FOUND for that GET only, never proof of NOT_SENT.
Failures are INCOMPLETE/INVALID/EXPIRED/REVOKED, with no fabricated successful facts.

Reports retain raw synthetic response/fault, exact digest, parsed OrderView when
supported, independent acquisition timestamps/monotonic bounds and local context.
authenticated, durably_confirmed, trading_authorized and retry_authorized remain
false. Sanitized JSON contains no identifiers/raw data/prices and labels currentness
NOT_ASSESSED, previous POST UNKNOWN and durable recovery completion false.

Currentness requires independently supplied current context, strict actual graph
validation and reconstruction of the complete expected report from private captured
inputs/timing. Candidate values/digests never build the oracle. Same-collector data
consistency is not provenance. UTC and monotonic expiry/rollback checks follow all
parsing/copying/construction work at publication and currentness. Recreated collectors
have no old proof and cannot automatically attest old reports. Explicit observation
is required after interruption; no retry, permit or Kill Switch rearm occurs.

New synthetic tests cover full field/request/account/broker binding; missing
account_id and response; malformed JSON/numbers/status and unsupported order fields;
404/429/5xx/authentication/fault results; partial/terminal states; exact nanosecond,
future/stale/invalid timestamps; every local context revision/epoch; forged report
types/content/recomputed hashes; detached aliases; UTC/monotonic/expiry boundaries;
delayed constructors and currentness; thread/reentry/injection rejection; and hard
child-process exit. A disposable canonical fixture verifies byte-identical database,
journal/checkpoint, order/fee/cash reservations and Kill Switch, including rejection
of a report used as a dispatch permit. Network, credential loader, SQLite/recovery,
real backend and POST traps remain active during observation.

Actual environment: existing locked Python **3.12.16** environment
`/private/tmp/alphaforge-pr25-ci.iRdKSR`, Ruff **0.17.4**. No dependency setup,
credentials, .env or broker access. All pytest runs used:

```sh
env -u PYTHONPATH -u PYTHONHOME PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  MPLBACKEND=Agg MPLCONFIGDIR=/tmp/alphaforge-matplotlib TZ=UTC \
  /private/tmp/alphaforge-pr25-ci.iRdKSR/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_recovery_get.py
```

- Focused: **133 passed**, 3 dependency warnings, 1.72s.
- Relevant regression: **2248 passed**, 231 dependency warnings, 80.81s. Same
  interpreter/environment/pytest flags with the following exact paths:

```text
tests/test_recovery_get.py tests/test_order_http.py tests/test_http_coordination.py
tests/test_http_response_slots.py tests/test_http_response_snapshots.py
tests/test_transport_attachment_lifecycle.py tests/test_owner_session.py
tests/test_owner_session_safety.py tests/test_guarded_handoff.py tests/test_guarded_markers.py
tests/test_guarded_traces.py tests/test_pinned_execution.py tests/test_durable_execution.py
tests/test_coordination.py tests/test_fake_execution.py tests/test_reconciliation.py
tests/test_controlled_get.py tests/test_financial_evidence.py tests/test_financial_content.py
tests/test_financial_audit.py tests/test_readiness.py tests/test_evidence_bridge.py
```

- Full: same environment prefix, plus
  UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR and
  UV_CACHE_DIR=/tmp/alphaforge-uv-cache, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4424 passed**, 2460 dependency warnings, 154.89s. Warnings were not suppressed.
- `/private/tmp/alphaforge-pr25-ci.iRdKSR/bin/ruff check .`,
  `/private/tmp/alphaforge-pr25-ci.iRdKSR/bin/ruff format --check .` and
  `git diff --check` passed; **160 Python files** formatted. Existing source and
  tests unchanged; only the new modules/test and this milestone/contract doc change.

Limits are explicit in CONTROLLED_RECOVERY_GET.md. This validates caller-supplied
synthetic assertions, not authenticated credentials/account/owner/journal facts or
real broker clock synchronization. No account-wide fencing, authenticated replay/
revocation service or cross-process currentness. Currentness does not continuously
hold a lease after returning. No SQLite/schema/journal/codec, reservation/risk,
Contract A/B, SIP/SYNTHETIC, permit, Stop/Handoff, pinned writer or historical gate
changes. No real GET/POST activation, CLI, Dashboard, push, PR or merge. Independent
Astra High should challenge context binding, account presence, input/report alias
isolation, content/type-forgery resistance, final time gates, 404/fault meaning,
restart/revocation and complete absence of durable/execution side effects.

## PR #29 — detached response-allocation snapshots, 2026-11-09

Started clean `feature/b3e5-offline-owner-session` at audited
`8f82b47831f40b13da8114f647c251e748862d26`; main, origin/main and merge base remain
`47c748ff5d53380ce2e47fe27941e2cb7cba4410`. The user reports that independent
revalidation passed the previous cross-attachment High and found this Medium alias
defect. No new independent implementation approval is claimed.

Before production edits, new POST and GET regressions both failed: after successful
allocation, object.__setattr__ replaced the caller's original reply.body. Broker ID
77777777-7777-4777-8777-777777777777 and the replacement raw hash appeared in parsed
HTTP evidence, the BROKER journal state and checkpoint. Both failed assertions
expected the allocation-time body. Synthetic temporary databases and existing
socket/credential/.env/real-HTTP traps were active. Before log:
`/private/tmp/alphaforge-pr29-snapshot-before.log` (**2 failed**, 0.95s).

Only `http_coordination.py` changes in production. A small _response_snapshot
function reconstructs exact HTTPReply(status, body) or HTTPFault(code,
potentially_sent) values before script_for acquires M. Immutable atoms may be
shared, but no caller wrapper/dictionary is retained. Fault construction reuses
its original validator. HTTPReply's malformed immutable built-in scalar fixtures
remain unchanged for the existing parser; no JSON parsing, normalization, coercion,
generic copy/serialization hooks or extra body copy. Unsupported containers,
subclasses, arbitrary field objects and incomplete models reject before publication.
The existing parser still enforces response size and semantic limits.

Under M, script_for rechecks the exact registered slot, current attachment/owner
generation, ACTIVE lifecycle and RESERVED allocation before publishing snapshot
plus QUEUED state. Close, claim and another producer winning during construction
cannot be overwritten. Failures leave no partial QUEUED state. Snapshot construction
and fault validation are tested outside both M and G. Capability identities,
registration, claim/delivery/replay paths and all financial rules remain unchanged.

The same two original probes now pass without re-enqueue: consumed broker ID
33333333-3333-4333-8333-333333333333, raw hash, typed evidence, BROKER history and
checkpoint all refer to the allocation-time body. The caller remains modified
exactly as the test left it; the implementation never rewrites it. Another account's
slot, database bytes and cash/fee reservations remain unaffected.

Actual environment: Python **3.12.16**, Ruff **0.17.4**, existing locked environment
`/private/tmp/alphaforge-pr25-ci.iRdKSR`; no dependency setup or network required.
All pytest commands run with PYTHONPATH/PYTHONHOME unset, PYTHONDONTWRITEBYTECODE=1,
PYTHONNOUSERSITE=1, MPLBACKEND=Agg, MPLCONFIGDIR=/tmp/alphaforge-matplotlib and TZ=UTC.
Focused command (the original before/after probes use the same command with `-s`):

```sh
env -u PYTHONPATH -u PYTHONHOME PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  MPLBACKEND=Agg MPLCONFIGDIR=/tmp/alphaforge-matplotlib TZ=UTC \
  /private/tmp/alphaforge-pr25-ci.iRdKSR/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_http_response_snapshots.py
```

- Original after-fix probes: **2 passed**, 3 dependency warnings, 1.18s.
- New snapshot tests: **41 passed**, 3 dependency warnings, 2.64s. Includes status
  and all valid fault code/sent combinations, exact malformed/oversize payloads,
  repeated use of one caller input, unsupported mutable/nested objects and poison
  hooks, missing/invalid models, constructor failure, close/claim/producer races,
  and another thread acquiring M/G during construction/validation.
- Related regression: **1444 passed**, 3 dependency warnings, 73.95s. Same interpreter
  and pytest flags, with the exact paths:

```text
tests/test_http_response_snapshots.py tests/test_http_response_slots.py
tests/test_transport_attachment_lifecycle.py tests/test_owner_session.py
tests/test_owner_session_safety.py tests/test_guarded_handoff.py
tests/test_guarded_markers.py tests/test_guarded_traces.py tests/test_pinned_execution.py
tests/test_http_coordination.py tests/test_coordination.py tests/test_durable_execution.py
tests/test_fake_execution.py tests/test_reconciliation.py tests/test_order_http.py
```

- Full command: same environment prefix, plus
  UV_PROJECT_ENVIRONMENT=/private/tmp/alphaforge-pr25-ci.iRdKSR and
  UV_CACHE_DIR=/tmp/alphaforge-uv-cache, then
  `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`.
- Full regression: **4291 passed**, 2460 dependency warnings, 154.44s. Warnings
  were not suppressed; log `/private/tmp/alphaforge-pr29-snapshot-full.log`.
- `/private/tmp/alphaforge-pr25-ci.iRdKSR/bin/ruff check .`,
  `/private/tmp/alphaforge-pr25-ci.iRdKSR/bin/ruff format --check .`, and
  `git diff --check` passed; **156 Python files** formatted. No existing tests or
  assertions were edited, skipped or weakened.

Guarantee: caller-side changes after successful allocation do not affect the
snapshot. No general atomic snapshot under concurrent reflective input mutation,
protection against private-state mutation, authentication or new execution authority.
No schema/codec/grammar, Slot/Attachment isolation, permit, pinned writer, G decision,
reservation/risk, Contract A/B, SYNTHETIC/SIP or real HTTP activation changes.
No broker requests, credentials, real account databases, push, PR or merge.
The new commit must return to the independent Astra High review for acceptance.

## PR #29 — attachment-scoped synthetic response lifecycle, 2026-11-09

Verified clean `feature/b3e5-offline-owner-session` at
`968b72ff1fb5a7d6c00e53f86c5b44e09d1ffe07`; main, origin/main and merge base are
`47c748ff5d53380ce2e47fe27941e2cb7cba4410`. This implements the user's bounded
response-slot architecture. No new independent Astra implementation PASS is claimed.

Before production edits, six newly authored reproductions all failed: closed X's
POST/GET consumed by Session A; live X/Y reverse-order POST; same account/different
full databases with identical client IDs; missing account_id falsely attributed
through a shared reply pool; enqueue/close followed by another Session's consumption.
Distinct synthetic diagnostic fields made raw response hashes distinguishable.
Recorded actual attachment/database, requesting account, consuming HTTPAttempt and
response digest; the old global FIFO transferred those bodies despite correct
request routing. Temporary databases and socket/credential/real-HTTP/.env traps only.

Removed the global submission/lookup reply sources. Nonempty legacy constructor
and script calls now reject explicitly, including sole-attachment use. Empty
construction remains supported. `reserve_response(operation)` allocates an opaque
identity after canonical prepare; `script_for(slot, reply)` assigns one exact
authored reply/fault. Membership binds transport, attachment, adapter/core, complete
account/database/path, exact owner/epoch, canonical order/client ID, operation,
materialized wire fields and attachment-local attempt identity. Copy/digest equality
cannot convey allocation identity. Each claim uses its own one-response parser.

Slots follow RESERVED -> QUEUED -> CLAIMED -> RESULT_READY -> DELIVERED, with
NO_REPLY, INTERRUPTED and RETIRED fail-closed states. Only the earliest pending
slot within that attachment/operation is eligible. An empty earlier slot cannot
borrow a later reply. Missing replies produce the existing uncertain failure
envelope; stronger newly allocated GET evidence may resolve ordinary uncertainty,
never restore a permit or rearm Kill Switch. Result identity/request binding are
verified before retaining broker evidence and invoking the canonical BROKER barrier.

Attachments follow OPENING -> ACTIVE -> CLOSING -> RETIRED. Close marks CLOSING
under metadata M before waiting for W: no new allocations/enqueues. One attempt
selected before close may finish for its unchanged caller while close waits for W;
other slots retire immediately. Successful writer close retires all remaining
allocations, clearing raw queued bodies but retaining diagnostic record/delivery
facts. Failed close stays CLOSING; stale closes cannot retire a newer generation.
Factories publish ACTIVE only after initialization succeeds. No GC-based release.

M never acquires W/T/A/O/G or holds callbacks, parsing, serialization, SQLite,
clocks or waits. Actual handoff/claim uses nonblocking M. Post-handoff metadata
cannot initiate another request. Reentrant GET/POST rejects before a nested START.
The existing G admission decision, pinned writer, permits, risk/reservations,
financial evidence, SYNTHETIC/SIP gates and real HTTP-disabled state are unchanged.

Migrated synthetic fixtures to explicit coordinator-owned slots, including process
interruption scripts. New-generation recovery GET replies are authored after reopen;
no carry-over queue. A chained test hook is now limited to its exact coordinator.
AST comparison confirms all **487 preexisting assert statements** in the seven
migrated test files remain unchanged. No test outcome assertion was removed.

Actual verification in the existing locked Python 3.12 environment, PYTHONPATH and
PYTHONHOME unset, user-site disabled, no dependency or network setup required:

- Before repair: **6 failed** original contamination probes, 3 warnings, 1.78s.
- New response lifecycle matrix: **36 passed**, 3 dependency warnings, 2.48s.
  Covers reverse GET/POST, same-ID/different-DB, slot copy/reconstruction/replay,
  late/no replies, wrong fields/results, exact persisted broker/checkpoint facts,
  concurrent enqueue/parser/close, reentry, Stop, and three repeated reopens.
- Relevant attachment/Owner Session/pinned/guarded/HTTP/coordination/durable/fake/
  reconciliation regression: **1225 passed**, 3 warnings, 72.32s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4250 passed**, 2460 dependency warnings, 153.69s. Warnings were not suppressed.
- Ruff lint and format passed (**155 Python files**); `git diff --check` passed.

Only `http_coordination.py` and new volatile `http_response_slots.py` change in
production. No schema/codec, marker grammar, timestamp domain or replay algorithm
change. Supported historical formats replay only persisted evidence, never live
slots; actual child-process interruption/reopen coverage remains in the tests.
New allocations are not durable broker proofs, and old journals cannot establish
which fixture originally allocated a body. Synthetic slot authors are trusted;
missing account_id does not prove account identity. Immutable payload values may
author distinct allocations; single-claim is per allocation, not byte uniqueness.
No account-wide/cross-host fencing or protection against arbitrary private Python
mutation. No broker, credentials, actual trading databases, push, PR or merge.
Independent Astra High should challenge the full ownership table and slot state
graph in OFFLINE_OWNER_SESSION.md, both sides of close/claim, allocation forgery,
same-ID databases, response-to-journal binding and unchanged Clock/Stop replay.

## PR #29 — complete fake HTTP attachment lifetime repair, 2026-11-09

Started clean `feature/b3e5-offline-owner-session` at audited
`7d118562e13cc374955c1fdecb1f35fd650581f0`; main/origin/main remain
`47c748ff5d53380ce2e47fe27941e2cb7cba4410`. The user reported one remaining High
attachment-lifetime finding. This entry supersedes the earlier last-host-based
lease assumption; no new independent audit approval is claimed.

Before production edits, both new original-scenario regression cases failed.
Legacy X and Y shared FakePaperHTTP; closing Y left callable X, but Session A's
claim succeeded and changed A's database. With colliding client-order-ID prefixes,
X's later refresh emitted a GET for A's different account. In the same-account,
different-database variant, X's dispatch emitted a second POST for A's order.
Synthetic socket, credential-loader, real-transport and `.env` traps were active.

FakePaperHTTP now owns a registry of every HTTP adapter attachment and in-flight
initialization, including legacy coordinators. Exact opaque attachment identity,
adapter, core, immutable account/database/path and current owner/epoch are checked
at actual send/query. A per-thread validated caller context selects the route;
the last-host pointer is diagnostic only. Response evidence is attachment-local;
fake handoff receipts retain their exact database binding across explicit restart.
Same client IDs cannot select another database's receipts. Exclusive Session claims
reject while any other attachment or initialization remains, before clock/DB work.

Close unregisters only its exact attachment after writer close succeeds under W.
It cannot release a different live caller; failed close retains the registration
until explicit cleanup. Failed initialization fences/removes only its newly created
attachments. Old/double closes cannot revoke a subsequent Session. No GC/destructor
or closed-host scan decides release. Metadata never acquires W/T/G or performs I/O;
actual boundary checks acquire metadata nonblockingly, fencing on contention rather
than waiting after final authorization/G. Admission and uncertain-result semantics
are unchanged. Playback transports detach explicitly at the command boundary.

After repair both original Session claims reject before changing A's bytes. X's
own GET or POST remains correctly attributed, with exactly one POST and no automatic
retry. Valid legacy sharing remains usable with per-caller responses and repeated
restart. The new tests also cover both close orders, three stale/forged token forms,
unsupported raw calls, failed open/reuse, opening before attachment, concurrent
queries/close, delayed/failed writer close and post-admission metadata contention.
The contention test preserves a replayable interrupted prefix and three successful
reopens, reservations intact, Kill Switch ON and consumed permit unusable.

Actual verification uses the existing locked Python 3.12 environment with
PYTHONPATH/PYTHONHOME unset and user-site imports disabled:

- New lifecycle regressions: **21 passed**, 3 dependency warnings, 1.51s.
- Owner Session, guarded Stop/markers/traces, pinned, HTTP, coordination, durable,
  fake and reconciliation regression: **1189 passed**, 3 warnings, 69.92s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4214 passed**, 2460 dependency warnings, 151.06s. Warnings were not suppressed.
- Ruff lint and format passed (**153 Python files**); `git diff --check` passed.
  Existing tests were not edited or weakened.

Production changes are confined to `http_coordination.py`. No new schema/codec,
Clock/Stop samples, marker grammar, permit path, risk/ledger or reservation rules.
Session core-clock fencing, pinned writer, G Stop arbitration, legacy replay,
SYNTHETIC/SIP/Funds and historical admission gates, and disabled real HTTP remain.
The registry is process/object-local, not account-wide or cross-host fencing.
Independent legacy clients can still explicitly authorize their own synthetic
attempts; preventing those globally is outside this contract. No Alpaca calls,
credentials, actual account databases, push or PR creation. Independent Astra High
should challenge all live attachments, failed factory cleanup, same-ID receipt
isolation, both close interleavings, metadata contention after G and unchanged
Clock/Stop/replay corruption rejection before approving the new commit.

## PR #29 — exclusive fake transport and clock interruption repair, 2026-11-09

Started clean `feature/b3e5-offline-owner-session` at audited
`0080297979030666b4d3c5dc724cbcd5437bc647`. The user reported independent Astra High
FAIL with two High findings. No new independent approval is claimed here.

Before production edits, four new regression cases failed on that commit. A
standalone two-account reproduction accepted B's open with A's FakePaperHTTP,
changed B's database and rebound the host. B's attempt succeeded; A's later attempt
raised an error but generated another HTTP request for B's account. Separate
one-shot UTC failure and monotonic rollback probes each persisted dispatch
START/DONE with two clocks and no Stops, then failed three reopens with StorageError.
Failed reopens left bytes unchanged and generated no further requests; they could
not inspect the quarantined order through successful recovery.

Added an opt-in, identity-based volatile attachment lease to FakePaperHTTP. Session
claims it before clock/SQLite work; competing claims reject before candidate
acceptance or foreign database mutation. Coordinator entry points cannot rebind a
Session-owned transport without its private opening token. Exact host/account/
database/path and post-restart owner identity are pinned. Context checks and actual
fake handoff/query checks share this contract. Failed initialization and close
release only the exact held token; a stale close cannot revoke a later owner. A
closed writer permits fixture restart/reuse, while a merely fenced live core does
not. The short metadata lock never acquires W/T/G or performs I/O/callbacks.

Session's core-clock callback now fences the actual bound core before propagating
UTC, monotonic, ordering, expiry or attachment failure, including opening failures.
Inherited cleanup may catch an error, but the existing failed-core gate prevents
incomplete traces from being committed as DONE. The last valid committed prefix
remains authoritative. No synthetic replacement timestamps, new markers, schema,
codec, replay grammar or trace consumption exceptions. Cleanup exceptions cannot
restore a consumed permit or certify durable Stop. Guarded HTTP changes are limited
to the facade's transport-access hooks; its replay and G arbitration are unchanged.

The standalone after-fix probes rejected B with StorageError before any byte change,
retained A's host and completed one correctly attributed A request. Both one-shot
clock probes left START-only interrupted tails, then opened successfully three
times: stable order/idempotency identity, cash 200 and fees 1 reserved, Kill Switch
ON and zero submissions. Later failure points with admitted/unknown outcomes retain
POTENTIALLY_SENT; supported committed BROKER evidence still validates on recovery.
Rehashed invalid DONE/Clock/Stop histories continue to reject without recovery writes.
Existing invalid journals are not silently repaired or migrated.

Actual verification in the existing locked Python 3.12 environment, no PYTHONPATH
override:

- **60 new safety cases passed**, 3 dependency warnings, 16.24s: concurrent claims,
  two accounts/databases, same client IDs, A/B/A reuse and stale close, failed open,
  supported rebind attempts, five identity corruptions at actual handoff, six real
  dispatch sampling points with five clock faults, interleaved Stop, result/cleanup
  exceptions, I/O failures before/after five barriers, repeated restart and invalid
  trace rejection. Every new test retains network/credential/.env/real-transport traps.
- Relevant Owner Session/pinned/guarded/durable/HTTP/coordination/fake/paper/inventory
  regression: **1373 passed**, 3 dependency warnings, 76.99s. Existing tests unchanged.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4193 passed**, 2455 dependency warnings, 147.32s.
- Ruff lint/format passed (**152 Python files**); `git diff --check` passed.

Only owner_session, FakePaperHTTP attachment hooks and the guarded facade changed
in production. One canonical risk/reservation authority, pinned writer, irreversible
permit consumption, legacy formats, SYNTHETIC/SIP/Funds/historical gates and real
HTTP-disabled state remain intact. Tests use disposable synthetic databases; no
Alpaca requests, credentials/.env, actual trading databases, push or PR creation.
The lease is per object/process, not account-wide or cross-host fencing. Trusted
Python, local clocks, filesystem and canonical database assumptions remain. Fault
injection is deterministic, not a power-loss proof. Astra High should independently
retest attachment lifetime/cleanup, the six clock sites, Stop interleavings, valid
and corrupt prefix replay, and absence of real transport authority.

## PR #29 — bounded offline Owner Session and one-time permit, 2026-11-09

Verified clean main, origin/main and HEAD at
`47c748ff5d53380ce2e47fe27941e2cb7cba4410`, PR #28 merged, and its main CI success
(GitHub Actions run 42744732679). Created `feature/b3e5-offline-owner-session`.

Added only three production modules: owner_session, owner_session_models and
one_time_permit. One Session exclusively owns one existing open_pinned HTTP-v2
coordinator and writer lease. Recovery precedes validation of empty canonical
inventory and explicit SYNTHETIC evidence. Separate rearm, full-scope detached
challenge, exact synthetic confirmation and private identity-only registry issue
one noncopyable/nonserializable outer permit. The earliest evidence/financial/
owner/session/order bound or 15 seconds limits its UTC/monotonic lifetime.

run_once irreversibly consumes the permit before calling existing prepare,
authorize and dispatch under the original writer lock. Each precise command,
journal suffix, checkpoint and materialized state is checked using canonical
non-writing replay before advancing the private expected revision. No alternate
intent/key inputs or original-revision shortcut. The core clock checks the active
outer scope after blocking dispatch locks; original G admission remains the Stop
linearization boundary. Later Stop cannot revoke an admitted attempt. Durable Stop
success requires the existing committed Kill Switch ON attestation; untrusted
volatile snapshots are fenced without persisting them merely for cleanup.

Scope inspection exposed an optional existing FakePaperHTTP pre-handoff pause
failure outside the supported Session path: a FakePause timeout before recorded
gate samples produced zero fake requests but three StorageError reopens. Instead
of modifying historical replay, Session rejects `before_handoff=FakePause(...)`
before opening the database and in later context checks. Two permanent regressions
verify byte-identical pre-open rejection and rejection before dispatch after
mutation. The same standalone synthetic probe after restriction has zero requests,
three successful reopens and Kill Switch ON. Transport-lock contention remains
supported and tested. The underlying optional legacy test mode is not repaired or
claimed safe by this increment.

Actual verification in the existing locked Python 3.12 environment, without a
PYTHONPATH override:

- New Owner Session suite: **101 passed**, 3 dependency warnings, 8.36s. Covers
  scope/Decimal/hash mutations, registry/copy/replay rejection, all nine imported
  stamp kinds, expiry/rollback/UTC-monotonic disagreement, reentrant callbacks,
  concurrent runs, Stop before/after G, rearm races and failed Stop persistence.
- Crash injection before/after prepare/authorize/dispatch START, declarations,
  admission and BROKER/DONE, plus volatile challenge/issuance/consumption windows:
  repeated reopening never restores an outer capability or sends automatically.
  Timeout/malformed outcomes retain canonical cash/fee reservations and uncertainty.
  These are deterministic in-process interruption tests, not an OS power-loss claim.
- Relevant pinned/guarded/durable/HTTP/coordination/fake/paper/inventory regression:
  **1313 passed**, 3 dependency warnings, 64.79s, including legacy replay coverage.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4133 passed**, 2455 dependency warnings, 134.60s. Existing tests unchanged.
- Ruff lint/format passed (**151 Python files**); `git diff --check` passed.

Socket, HTTPS, credential-loader, .env, wire-exchange and real order transport traps
guard every new test. Only disposable synthetic databases were used. No existing
production modules, schema v2, journal grammar/codec, historical replay, canonical
risk/reservations, SIP, Funds, Contract A/B or historical execution gates changed.
No authentic broker request/evidence, credential access, real financial/operator
authority, transport activation, push, PR or merge. Local clock/filesystem/Python
callbacks and a trusted single Mac/account/database/process remain assumptions;
no protection against malicious in-process mutation or cross-host clones is claimed.
See OFFLINE_OWNER_SESSION.md for the exact contract and independent Astra audit
checklist. Independent review of this new implementation remains pending.

## PR #28 — complete interrupted-prefix trace validation, 2026-11-09

Continued clean `feature/b3e5-offline-owned-execution` at audited
`4826a31e45d0cf1f9af2bbd7197cf0ff43a2d54d`. The user reported one remaining Medium
after independent review; the earlier declaration/marker fixes remain intact.

Before modifying production code, six independent synthetic probes demonstrated
acceptance of semantically invalid traces: impossible declaration Stop, impossible
admission Stop, missing admission Stop, missing admission clock, extra declaration
clock and extra admission Stop. Each rehashed history with a matching external
anchor passed candidate acceptance, appended INTERRUPTED/START/DONE, advanced epoch
1 to 2 and changed database bytes. All six new rejection tests failed on the old
commit. Root cause: manual interrupted restoration checked types/prefixes/last time
without executing the command to prove exact trace consumption.

HTTP-v2 now performs non-mutating execution-prefix verification before canonical
interrupted recovery. Structural grammar checks remain first; canonical replay
processes groups in order. A private storeless replica reconstructs the already-
verified preceding history and runs the same command/adapter using recorded clocks,
Stops, admission decisions and private HTTP playback. At the final committed
barrier, exact payload/state and complete queue consumption are required. A private
playback-only exception captures that boundary before cleanup can obscure it.
Earlier branch exit, impossible Stop, missing samples or unused samples rejects
the history before pinned candidate acceptance, recovery writes or owner return.

No new persistence format, sample-count table, financial ledger or lifecycle rules.
START-only tails have no persisted trace arrays; only their existing closed framing
and conservative restart semantics apply. DONE uses canonical complete replay.
Older INTERRUPTED groups are validated in order; a later restart cannot mask them.
Already-validated groups are reconstructed without recursively spawning duplicate
verifiers. The verifier cannot read a fresh clock or use live G decisions to justify
history. Its private playback handles/owners are never published or persisted.

After repair, the same six standalone probes all returned StorageError with zero
candidate promotions, zero recovery appends and byte-identical source databases.
Permanent rejection tests also preserve complete database/sidecar manifests and
caller request history. Earlier malformed declaration regressions still pass.

Actual verification in the existing locked Python 3.12 environment, no PYTHONPATH
override:

- **95 new cases** in test_guarded_traces: all 10 supported commands' DONE traces,
  START-only boundaries, prepare/dispatch-declaration/admission/BROKER/query prefixes,
  missing/extra/impossible and correlated trace mutations, earlier INTERRUPTED groups,
  repeated recovery, multiple interrupted queries, advancing/reordered clocks,
  denied admission with a false sampled Stop, distinct startup clock, preserved
  journal prefixes, no caller transport use and conservative reservations.
- Relevant paper/fake/durable/coordination/HTTP/pinned/inventory regression:
  **1212 passed**, 3 dependency warnings, 55.23s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **4032 passed**, 2453 dependency warnings, 125.97s. Existing tests unchanged.
- Ruff lint/format passed (**146 Python files**); `git diff --check` passed.

Only guarded_http production code changed. Pinned lease/anchor acquisition, shared
G arbitration, schema/codec, legacy profiles, canonical risk/reservations and
execution/Kill Switch gates are unchanged. No broker requests, credentials/.env,
actual trading databases, network enablement, push, PR or merge. Unknown outcomes
retain reservations without blind resubmission. Additional prefix reconstruction
cost grows with interrupted history; existing bounded startup limits still apply
and may reject long histories. Source authenticity, unrecorded work after the last
barrier and real broker clock/fencing guarantees remain unproved. Independent Astra
High review of the exact new commit remains required; no re-approval is claimed.

## PR #28 — strict HTTP-v2 recovery marker remediation, 2026-11-09

Continued `feature/b3e5-offline-owned-execution` from audited
`91fd25ba94636a82230ad1736e27ac59c68bba5d`, initially clean. The independent audit
reported one Medium; this entry records developer remediation, not independent
re-approval. Pinned writer acquisition and shared Stop/handoff arbitration are
preserved, with no changes to their implementation.

Before editing production code, two new regression cases failed against that
commit. A separate disposable probe confirmed both: changing the first dispatch
declaration from PREPARED to BROKER, or adding an unsupported decision field to it,
while recomputing chain/external tip, was accepted and appended INTERRUPTED, START
and DONE. Database bytes changed, though fake sends remained zero. Root cause:
the v2 interrupted path sliced away the declaration kind before checking it, and
the inherited declaration restorer ignored extra fields.

Only guarded_http production code changed. A profile-specific whole-history grammar
pass now precedes canonical semantic replay; interrupted-tail framing is checked
again before any marker slicing/restoration. Exact command-specific ordering,
field sets, native trace/decision types, version, frame prefixes, SUBMIT versus
LOOKUP, state shape and terminal envelopes are required. Dispatch restoration binds
the original issued handle/order/account/database/owner/intent; admission checks
reuse existing approval/readiness validators at recorded decision time. Canonical
state/outcome/reservation/observation replay remains authoritative. RECOVERY is
never emitted by this execution profile and is rejected rather than reinterpreted.

After repair, the same standalone probes both returned StorageError with zero
append calls, unchanged database bytes and zero fake sends. Permanent negatives
also assert no pinned candidate promotion, unchanged complete file/sidecar manifest
and no additional fake HTTP request, even with forged matching journal hashes.
No malformed record is repaired, discarded or migrated.

Actual verification using the existing locked Python 3.12 environment without a
PYTHONPATH override:

- **129 new synthetic cases** in test_guarded_markers: kind substitutions,
  missing/duplicate/reordered records, exact/missing/extra/type-confused fields,
  duplicate serialized keys, decision versions, command/handle/intent binding,
  wrong HTTP operation, impossible declaration/handoff states and malformed
  response envelopes. Valid prepare/query/control/restart prefixes recover across
  repeated opens; START-only tails reject unknown handles but preserve genuine
  duplicate attempts. Existing dispatch crash-window and no-resend tests still pass.
- Relevant paper/fake/durable/coordination/HTTP/pinned/inventory regression:
  **1117 passed**, 3 dependency warnings, 47.95s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **3937 passed**, 2453 dependency warnings, 119.05s. Existing tests unchanged.
- Ruff lint/format passed (**145 Python files**); `git diff --check` passed.

Legacy profiles, SQLite schema/codec, journal hashes/bytes, canonical risk and
reservation accounting, Kill Switch, Stop/G locking and external-anchor acquisition
are unchanged. Uncertain sent state still retains reservations and never blindly
resends. This is journal-consistency validation, not source authentication or proof
of a broker event. The existing trusted-local-filesystem/external-anchor limitations
and offline/non-authorizing gates remain. No credentials/.env, real databases,
Alpaca GET/POST, execution enablement, push, PR or merge. Independent Astra High
review of the exact new commit is still required.

## PR #28 — pinned writer and shared fake handoff infrastructure, 2026-11-09

Verified existing `feature/b3e5-offline-owned-execution` at clean main/origin/main
`3ebf037ed1f70648d695d448facd2e44932abb7c`, GitHub main/merged PR #27 and successful
main CI [42724885435](https://github.com/liltonyli/AlphaForge/actions/runs/42724885435).
Continued that branch; no second branch was created.

Before editing, disposable independent probes showed that ordinary legacy reopen
could adopt a changed journal across the observation/writer gap (sequence 0 → 2),
and that Stop registered immediately before the legacy fake `_send` boundary could
still be followed by one fake send. The new pinned startup rejects that old anchor
without changing source bytes; Stop before v2 admission produces NOT_SENT/zero sends.
Ordinary legacy open was not previously an externally pinned startup guarantee.

Added ExecutionOpenAnchor/staged pinned storage and DispatchControl/explicit
offline-single-order-http-v2 coordinator. Writer independently acquires and retains
the stable exclusive lease; it never adopts an observer lease. FD-derived memory
SQLite preflight checks independent pins, chain/checkpoint/materialized reservations
and complete canonical replay before writable connection/baseline acceptance.
Pinned read/revision checks cannot refresh external expectations. Existing observer
supports the new profile without changing its acquisition/nonmutation mechanism.

Stop registration and fake handoff admission share short G; dispatch nesting is
W → T → A → O → G. No I/O/callback/clock/serialization/wait runs under G. Versioned
decision barriers outside G precede fake emission, replay uses recorded decisions,
and unknown formats fail closed. Later Stop cannot undo an earlier admission.
Tickets remain pending until canonical Kill Switch ON completion; failed persistence
returns ERROR/fenced. Existing journal/schema/risk/HTTPAttemptV2/lifecycle validators
are reused; legacy profile semantics and journal encodings remain unchanged.

Actual verification using the locked Python 3.12 environment, no PYTHONPATH override:

- **94 new cases** across pinned acquisition and guarded handoff tests. Same/cross-
  process contention, gap/inode/symlink/hardlink/sidecar/identity/revision failures,
  byte-preserving rejected preflight, corrupt/rehash-invalid histories, expiry/
  rollback, independent candidate identity, reentrant commands, both race winners,
  concurrent Stop/rearm, pending visibility, failed durable Stop, lock contention,
  unknown outcomes and no resend. Real subprocess exits exercise pre-acceptance
  and committed decision/BROKER/DONE; interruption during recovery/restart and
  repeated opens preserve reservations/identity and invalidate old permits.
- Relevant paper/fake/durable/coordination/HTTP/inventory regression:
  **988 passed**, 3 dependency warnings, 40.67s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **3808 passed**, 2453 dependency warnings, 113.25s. Existing tests unchanged.
- Ruff lint/format passed (**144 Python files**); `git diff --check` passed.

No credentials/.env or real account records were accessed; no broker/network call,
execution activation, push, PR or merge. Updated execution/trading documentation and
[exact infrastructure contract](PINNED_EXECUTION_INFRASTRUCTURE.md).

Limitations: advisory locking assumes one trusted local Mac, canonical database and
cooperating filesystem users; no hostile same-user or cross-host fencing. External
anchor protection/refresh is not implemented. Failure after accepted recovery writes
may advance the journal and needs independently retained updated pins; no auto-refresh.
G admission is not proof of actual POST and is not atomic with SQLite/transport.
No full Owner Session, new operator challenge/outer permit, authentic evidence
admission, real GET/POST or automatic uncertain reservation release. Imported evidence
remains unverified. SYNTHETIC/SIP/Funds and historical gates are unchanged. Independent
Astra High review of the exact new revision remains required; no approval is claimed.

## PR #27 — controlled offline Paper GET binding, 2026-11-09

Verified clean main/origin/main and GitHub main at
`4bd750087b0a3779baa9f08cccac77cc6425d0fe`, merged PR #26, and successful main CI
[42622047827](https://github.com/liltonyli/AlphaForge/actions/runs/42622047827).
Created local `feature/b3e5-controlled-get-evidence` from that baseline.

Added controlled_get and controlled_get_models, without modifying existing clients,
financial/readiness/risk contracts, inventory, transport or execution code. Frozen
schema-v1 context binds account/Paper origin, opaque credential-context identity
and epoch/expiry claims, session, exact intent/ReadinessPolicy, contract versions,
six GET scopes, feed/clock basis and pagination. Only authored scripted responses
are accepted; owned existing read-only/market clients use a concrete internal
script transport and synthetic parser placeholders, never a credential loader or
wire backend. No public network activation, URL/transport injection or CLI exists.

Receipts preserve exact actual synthetic GET requests, context identities,
acquisition times/statuses/faults and raw hashes. Existing parsers preserve broker
IDs, Decimal values, lifecycle and original market nanosecond strings. Orders use
unfiltered OPEN cursor traversal; page/response ID conflicts, truncation, later
failures, scope/session substitutions, extra responses and inconsistent account
brackets cannot publish a complete bundle. Supported existing positions/orders
remain observed but block existing Readiness. Empty pages do not establish activity
coverage, settlement or account-wide consistency. Market account association is a
configured context claim, not broker-signed identity.

The Bridge always receives IMPORTED_UNVERIFIED plus missing fees/funds/local;
activity/liability coverage remains explicitly missing. No Contract A/B conversion,
policy approval, operator permit, SQLite operation or Kill Switch change. Successful
bounded capture is COLLECTED_UNVERIFIED, not execution readiness or reconciliation.
Same-instance currentness validates the actual runtime graph and retained issued
digest/instance namespace, checks expiry and monotonic evaluation, and rejects
mutations/recomputed caller hashes/replaced collectors. Single-use collection and
local revocation are volatile simulations, not an external authority or durable
replay/fencing service. Caller-created labels or complete fake contexts remain
unauthenticated. Trusted clock callbacks are not sandboxed Python.

Actual verification in the existing locked Python 3.12 environment without a
PYTHONPATH override:

- **97 new adversarial cases**, with socket/DNS/HTTP/credential/storage/execution
  traps: offline defaults, exact requests, pagination, identity/context confusion,
  API errors, missing activity coverage, unsupported holdings, source/feed/clock
  ambiguity, raw nanoseconds, expiry/rollback/duration boundaries, delayed mapping/
  validation/hash publication, nested mutations, forged contexts, collector replay,
  revocation, concurrency, redaction and no permit/network activation.
- Relevant GET/market/Bridge/Readiness/financial/spending regression:
  **1320 passed**, 332 dependency warnings, 10.99s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **3714 passed**, 2451 dependency warnings, 108.17s. Existing tests unchanged.
- Ruff lint/format passed (**138 files**); diff checks passed.
- A separate in-memory probe with network/credential/SQLite traps observed OFFLINE
  default, 10 coherent synthetic GET receipts without authority, rejection of an old
  report by a replacement collector, rejection of report mutation, and INVALID for
  a mixed-session response. No broker request or authentic account data was used.

No push, PR, merge, credentials/.env access, actual trading DB access or Alpaca call.
Independent Astra High review of the exact local revision remains required.
Protected production acquisition/credential/revocation authority, authentic GET
compatibility, financial source/coverage authority and local owner handoff remain
unimplemented prerequisites. Passing this offline contract grants no real GET/POST.

## PR #26 — explicit activity coverage and local span remediation, 2026-11-09

Started from clean audited commit `9692a6e21d5b54c8640e6c1a6182f0c260756775`
on `feature/b3e5-paper-spending-cap-contract`. Before source changes, two permanent
regressions failed: absent activity/liability coverage and a 1ms local registration
with a one-second local capture both returned CONSISTENT_UNVERIFIED with H=201.
A separate fixture-driven probe observed the same results; no auditor script was
supplied. After repair they return INDETERMINATE and BLOCKED respectively, with
no computed headroom or candidate reservation.

Added frozen PaperActivityCoverage schema v1 with explicit account/Paper/USD,
exact policy/account-capture fingerprints, source and coverage intervals,
exclusive expiry, completeness, unresolved activity, six gross pending obligation
amounts and revocation. Missing/incomplete/unsupported/stale coverage remains
INDETERMINATE; known nonzero activity/liabilities block even alongside missing
facts. Malformed or contradictory clocks/types fail INVALID. No field is inferred
from empty inventory or balances. Coverage participates in actual input hashing
and independent currentness recomputation. Old calls omitting it fail closed.

The local stamp must now independently fit its registration's inclusive
max_collection_span as well as the existing global collection limit. Original
timestamps are preserved. No timeout is extended. The existing positive synthetic
fixture now explicitly supplies coverage; its cash-boundary variants bind their
changed account captures. Existing test assertions and risk/fee rules are retained.

Actual verification:

- **66 new targeted regressions** cover both original failures, coverage gaps,
  stale/expired/revoked/source claims, nonzero obligations, binding conflicts,
  nested mutations/forged digests, non-authentication, 999/1000/1001us boundaries,
  independent global limits, registration expiry and clock rollback.
- Relevant spending/financial/Readiness/Bridge/inventory/coordination regression:
  **1052 passed**, 78 dependency warnings, 11.02s. The original 135 Contract B cases
  remain included, including A/B isolation and all six prospective fee categories.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **3617 passed**, 2301 dependency warnings, 100.45s. No failures.
- Ruff lint and format passed (**134 files**); diff checks passed.

Maximum positive outcome remains CONSISTENT_UNVERIFIED; no authority, real activity
collector or settlement ledger is introduced. Coverage labels/hashes/completeness
are unverified caller assertions and cannot establish real-world admission or
revocation truth. Contract A, fees/risk implementation, readiness/execution gates,
transport, journal, reservations and Kill Switch are unchanged. No credentials,
broker calls, actual trading DB access, push or PR. Independent Astra High re-audit
of this repair remains required; implementation/test success is not audit approval.

## B3-E5 — Paper-only simulated spending cap, 2026-11-09

Verified clean main/origin/main and GitHub main at
`b65f74826efdd499c4cf39aa44d14d2eef6b741f`; PR #25 was merged and main CI
[42610098175](https://github.com/liltonyli/AlphaForge/actions/runs/42610098175)
succeeded. Local development uses `feature/b3e5-paper-spending-cap-contract`.

Added frozen PaperSpendingPolicy/Inputs/Report for separate Contract B,
`paper_simulated_spending_cap_v1`, plus a bounded offline consistency vocabulary
and runtime-schema validator. Reused captured broker/local evidence,
InventoryExpectation, strict six-category fee validation, isolated Decimal math
and existing risk projection. The policy binds account, exact request, risk/fee
versions and content, inventory owner/epoch/revision/pins and local snapshot.
Complete zero exposure is mandatory; missing fields stay missing, and nonzero
remote/local obligations block rather than being netted. H floors the minimum of
explicit budget, Paper cash and buying power to cents. The hypothetical candidate
rounds notional plus the FULL intent fee budget upward to cents; modeled fees are
reported separately. No reservation is created, released or imported.

Reports can only establish CONSISTENT_UNVERIFIED, BLOCKED, INDETERMINATE or INVALID.
Authentication, approval, execution readiness and trading authorization are always
false. Currentness validates actual nested types and recomputes original/current
content from separately provided inputs; candidate digests cannot hide mutations.
Caller-controlled labels/review registries/pins cannot prove authority, settlement
or revocation completeness. Contract A's settled-funds semantics/validators,
Readiness, SYNTHETIC gate, SIP rule, coordination, journal, Kill Switch, broker
transport and historical admission code are unchanged. No codec registration,
network/credential access, existing trading DB inspection or execution path added.

Actual verification using the existing clean Python 3.12 locked-dependency test
environment, without a PYTHONPATH override:

- **135 new offline adversarial cases**: arithmetic/fee boundaries, Decimal
  context and types, missing/paginated exposure, policy/account/order/owner binding,
  expiry/revocation, forged registries, nested mutations/recomputed digests,
  sanitized serialization, A/B injection and trapped network/storage/permit paths.
- New plus relevant financial/Readiness/Bridge/local inventory/coordination
  regression: **986 passed**, 78 existing dependency warnings, 11.06s.
- Full `uv run --offline --no-sync python -m pytest -q -p no:cacheprovider`:
  **3551 passed**, 2299 dependency warnings, 100.40s. All original tests retained.
- Ruff lint and format passed (**133 files**); diff checks passed.

No authenticated Paper GET/POST, credentials/.env, push, PR or merge. Independent
Astra High review remains required. Authentic financial/evidence admission,
authority/revocation, owner handoff and real execution/recovery remain future work;
this milestone grants no Paper trading permission.

## B3-E4B — terminal evidence-publication gate, 2026-11-09

Started from clean audited HEAD `9bec17370b4a451ceaf4739ffd16cc45b8c352fa`
on `feature/b3e4b-local-inventory-readonly`. Six newly authored probes reproduced
the reported Medium defect before source edits: 0.4-second modeled delays in
LocalReadinessEvidence or InventoryReport construction crossed registration,
owner or duration bounds, yet returned OBSERVED with evidence. These probes
reconstruct the reported scenario; the separate auditor's script was not supplied.

The private collection helper now constructs the full candidate before final
source and owner revalidation. The public publication gate runs after collection,
resource cleanup and Decimal-context exit. It checks UTC ordering, exclusive
registration/owner expiry and inclusive collection duration, independently bounded
by monotonic elapsed time. Final UTC callback latency is conservatively charged
against its returned sample's remaining validity. Successful publication is the
direct return of the existing candidate after scalar checks, without further
constructors, filesystem operations, callbacks, serialization or cleanup.

Expired-owner candidates now return INVALID without evidence, including the
previous diagnostic BLOCKED case. The old boundary test is strengthened to this
rule; its exact UTC arithmetic fixes monotonic time to remove incidental callback
latency. Separate real-clock tests cover actual elapsed time. The earlier stamp
remains a conservative capture timestamp, not a publication/currentness guarantee.
The source lease protects capture and final verification, not future consumption;
new owners can invalidate pins after release. No hard real-time scheduler guarantee
or indefinite validity after return is claimed.

The independently confirmed SQLite path-reopen repair is unchanged. Only local
inventory publication logic, focused tests and documentation change. No execution,
Fee/Funds, broker, permission, reservation, Kill Switch or journal-write contracts
change. No credentials, broker requests, push, PR or merge.

Actual verification:

- **49 new publication tests**, including the six before/after constructor
  reproductions, 12 actual 0.4-second monotonic-clock delay cases, deterministic
  UTC/monotonic exact-boundary cases, delayed source verification and cleanup,
  clock anomalies, altered source/owner state, and callback-order tracing.
- Inventory-focused regression: **182 passed**, 3 existing dependency warnings,
  8.00s. Related execution/coordination/reconciliation/Readiness/Bridge regression:
  **1211 passed**, 78 existing dependency warnings, 33.45s.
- Complete Pytest suite: **3416 passed**, 2297 existing dependency warnings,
  108.63s. No test failures.
- The prior standalone pathname-replacement probe still rejects without WAL/SHM
  creation. Its delayed-digest expiry probe still returns no evidence and leaves
  source bytes unchanged.
- Ruff lint and format passed (**129 files**); diff checks passed.

The older completion-time/expired-owner descriptions below are historical and
superseded by this terminal publication contract. Independent Astra review is
still required; this implementation is not merge approval.

## B3-E4B — pathname-reopen and completion-time remediation, 2026-11-09

Started on `feature/b3e4b-local-inventory-readonly` at audited commit
`537047d67cf1f77c0e08d1902556b96c6439951a`, with a clean worktree.
The independent audit reported a High pathname-reopen race and Medium premature
completion timestamp. Both were reproduced locally before source changes using
synthetic databases: replacement just before sqlite3.connect created source WAL
and SHM files despite eventual INVALID; delayed final digest verification returned
OBSERVED even at registration expiry. Five new permanent cases failed before the
repair, covering the swap and mapping/final-digest delays beyond duration/expiry.

The reader now copies a bounded descriptor-derived image under the existing
owner lease and parses only a literal :memory: SQLite database via deserialize.
No source pathname/URI is supplied to SQLite and no temporary DB is created.
query_only, trusted_schema, authorizer, shared schema/hash/materialized-row checks
and storeless replay remain. Final source verification precedes the completion
sample; expiry, elapsed time, clock monotonicity and owner state are checked then.
No execution, financial, broker, schema or authorization implementation changed.

The original temporary reproduction now reports INVALID without WAL/SHM creation;
the expiry reproduction returns INVALID without evidence and unchanged bytes.
Tests cover replacement at open/digest/image/connect/deserialize/SQL/replay/mapping/
final-verification boundaries, memory-only SQL restrictions, unavailable deserialize,
exact expiry/duration/owner boundaries, rollback of the clock and simultaneous
readers/owners during final verification. Existing repeated-read, child-process
owner/crash, journal-corruption and byte/sidecar checks remain in the suite.

The old test's source SQLite BEGIN EXCLUSIVE expectation is explicitly revised:
the memory parser no longer participates in native SQLite source locking. A bare
SQL lock without byte changes is not a supported owner; the test checks the exact
pinned persisted snapshot and its blocking Kill Switch fact instead. Actual owner
exclusion still uses the unchanged StateStore lease and is tested in-process and
cross-process. All supported writers must cooperate with that lease. This is not
cross-host fencing or detection of every malicious same-user filesystem change.
The original implementation description below is historical and its pathname-open
and completion-time claims are superseded by this remediation.

Actual verification:

- **40 new security regression cases**; the original five failure cases pass.
- Relevant local/durable/fake execution/coordination/HTTP/reconciliation/Readiness/
  Bridge regression: **1162 passed**, 78 existing dependency warnings, 28.43s.
- Complete Pytest regression: **3367 passed**, 2297 existing dependency warnings,
  103.67s. No test failures. Source-side bytes and artifact inventory remain
  unchanged in repeated synthetic acquisition; intentional attacker substitutions
  are rejected without SQLite creating source sidecars.
- Ruff lint and format passed (**128 files**); diff checks passed.
- Verified locally on macOS with Python 3.12 and SQLite 3.53.1 (deserialize
  available); other Python/SQLite builds must pass the same suite or fail closed.

No broker calls, credentials, push, PR or merge. Separate independent review
remains required.

## B3-E4B — pinned SQLite local inventory inspection, 2026-11-09

Started from clean main/origin/main at
`dfcbe826e00928bcdfb8e764046a2e5ba31e974a`, independently checked against remote
main with git ls-remote. GitHub main push CI
[42593552778](https://github.com/liltonyli/AlphaForge/actions/runs/42593552778)
completed successfully. Local work is on
`feature/b3e4b-local-inventory-readonly`; no push/PR/merge or broker request.

Added `paper.local_inventory` with mandatory independent registration pins,
fixed redacted diagnostics and existing LocalReadinessEvidence projections.
The reader uses only existing O_RDONLY/O_NOFOLLOW descriptors, the existing
stable lease (no lock creation), and SQLite mode=ro/query_only with a restrictive
SQL authorizer. It rejects WAL headers, all rollback/WAL/SHM sidecars, unsafe
permissions/links/paths, wrong identities/epochs/tips and unsupported schema.
One read transaction and lease cover capture, validation, replay and final
inode/content/sidecar checks. Database size is bounded at 64 MiB. No immutable
URI, writable database connection, migration, initialization or recovery path.

Extracted the existing StateStore row/schema and chain/materialization validation
into shared functions, preserving writer behavior. Extracted volatile core setup
and added a private storeless history-inspection seam: all three existing v2
offline execution/coordination/fake-HTTP profiles reuse their current replay and
reservation authority. v1 lacks the required execution binding and is rejected.
Completed recovery records can be historically replayed; unfinished tails return
INCOMPLETE without applying new recovery, appending or claiming zero reservations.
Only immutable evidence escapes; no core, owner or permit handle is returned.

Evidence sums existing Decimal cash/fee reservations and symbol share reservations
once. Risk rows must match execution entries; unrepresented rows can only be
zero-reservation rejected prechecks. Partial fills, terminal observations and
quarantines retain the existing reservation behavior. Recovery/freshness faults,
unsupported local holdings and unresolved activity block readiness. Persisted
Kill Switch state is observed, never modified. No balance imports or new ledger.

Actual verification:

- **93 new tests**, including all three profiles, active owners in one and
  separate processes, reader/writer exclusion, closed-owner restart, independent
  tip rollback detection, symlink/hardlink/path/lease replacement, expiry and
  clock bounds, corruption with recomputed hashes, schema/profile mismatch,
  exact cash/fee/share totals and incomplete journal boundaries.
- Real synthetic child-process exits after BROKER commit cover dispatch and
  refresh; three repeat reads remain incomplete and non-mutating. Actual SQLite
  process crashes leave hot rollback/WAL artifacts; inspection rejects them
  without recovery. No production database is inspected.
- Read paths are trapped against writable StateStore initialization/append,
  DurablePaperCore.open, DurableExecutionCore.open/create/recovery, network and
  credential loading. Pre/post manifests compare file bytes, names, inode and
  modes; atime is intentionally not considered database-content mutation.
- Local/durable/execution/coordination/HTTP/reconciliation/Readiness/Bridge:
  **1036 passed**, 78 dependency deprecation warnings, 31.54s.
- Complete regression: **3327 passed**, 2297 dependency deprecation warnings,
  101.45s. All original 3234 tests remain unchanged.
- Separately authored temporary-database probe verifies active-owner rejection,
  valid quiescent capture, wrong tip and future schema rejection, unchanged bytes
  and artifact inventory.
- Ruff lint and format passed (**127 files**); diff checks passed.

The supported guarantee requires a trusted local POSIX filesystem and cooperating
owners respecting the stable lease. Registration pins are caller assertions,
not an authenticated anti-rollback authority. Jointly rolled-back/forged pins,
cross-host clones, NFS and hostile same-user filesystem mutation remain outside
the guarantee. No automatic registration capture or active-owner snapshot handoff
is implemented. A later owner restart invalidates the old epoch/tip; evidence
objects do not self-refresh and must never be reused as execution permission.
SIP, SYNTHETIC admission, Fee/Funds validation, disabled real HTTP, SQLite schema,
financial ledger, Kill Switch implementation and historical gates are unchanged.
Independent Astra review remains required; these implementation tests are not
independent merge approval.

## B3-E4A — complete nested evidence validation boundary, 2026-11-09

Started from clean `feature/b3e4a-fee-funds-validation` at
`ff9d4175fbd55da6a2929e359c254d3ee1c98c06`. Six new tests failed before production
edits: AccountView cash/buying_power/retrieved_at and OrdersQuery status replaced
by codec-tagged tuples passed currentness despite direct Readiness ERROR; fees
and funds expiration with an unimplemented timezone raised NotImplementedError.
Independent execution of the old helper/currentness and UTC functions from Git
objects confirms the same old/new outcomes without changing checkouts.

The new private report walker follows trusted declared dataclass annotations,
requiring exact concrete classes, scalar/enum types, optional/union alternatives,
tuple members/arity and declared instance fields. It descends into every child
before invoking existing semantic validators. Observation's generic record type
is resolved by endpoint to AccountView, OrderView or PositionView; OrdersQuery
is checked even with empty records. This covers all financial/Bridge/Readiness
reports, captures, records, findings, financial/asset/quote/session/local evidence
and stamps. No assumption that an outer __post_init__ validates its children is
needed. Missing fields cannot fall back to class defaults, and undeclared instance
fields are rejected. Unknown annotation forms fail closed. No schema, shared
codec or journal encoding was changed.

The shared UTC validator now narrowly translates unsupported timezone methods
raising NotImplementedError into the existing fixed invalid-clock error. UTC,
fixed-offset and ZoneInfo representations remain supported within existing
domain rules. The expanded timezone run also exposed a normalized-representation
gap: a non-UTC quote represented the same instant/digest but the existing risk
core rejected it while currentness returned true. Currentness now evaluates the
actual candidate using existing assess_readiness before independent financial
recomputation; no duplicate risk/session rules were introduced. Positive timezone
tests preserve the existing UTC quote requirement; negative tests enforce it.
The initial expanded full run had 3230 passed and two new timezone assertions
failed; after this coherence correction the final run below is fully passing.

Actual final verification:

- **26 new regression cases** include the six original failures, a generated
  full-field mutation matrix, populated OrderView/PositionView and timestamp-pair
  schemas, coordinated aliases/forged digests, missing/default/extra fields,
  unsupported clocks throughout the graph, cross-entry checks and valid timezone
  representations. Existing tests are unchanged.
- Independently generated outside authored tests: **1778 single-field mutations
  and 500 seeded two-field combinations**, all rejected on the final code. Both
  previous Medium amount/content cases remain false; valid unchanged reports
  remain true. Network/credential/storage/authorization/Kill Switch traps were
  active and not reached.
- Financial graph/types/content/trust/evidence/Readiness/Bridge: **657 passed**,
  76 existing dependency deprecation warnings, 4.23s.
- Complete regression: **3234 passed**, 2297 existing-family dependency deprecation
  warnings, 100.00s. All **3208 prior tests** preserved.
- Ruff lint/format passed (**125 files already formatted**), and diff checks
  passed. Changes are restricted to financial report validation/currentness, the
  narrow UTC exception normalization, new tests and documentation.

No new financial model, ledger, risk calculation, state machine, database or
execution capability. Currentness remains consistency with supplied unverified
claims, not reviewer authentication, settlement proof or authoritative revocation
freshness. IMPORTED_UNVERIFIED, informational READY, SIP/SYNTHETIC gates, disabled
real POST, reservations, Kill Switch and historical admission remain unchanged.
No credentials/.env access or broker calls. Full regression uses existing
temporary synthetic database fixtures. Delivery is local only, without
push/PR/merge; focused independent re-review remains necessary.

## B3-E4A — nested financial report runtime types, 2026-11-09

Started from clean `feature/b3e4a-fee-funds-validation` at
`b76f59615cccc31be26a09b6a5922dc495198fd4`. Before editing production code,
both new regression cases failed: replacing either fees.expires_at or
funds.expires_at with a datetime-tagged tuple retained the exact report digest
and incorrectly passed financial_claims_are_current. An independent script using
the original function from the Git object confirms true before, false after for
both cases, while the unchanged valid report still returns true.

Added one centralized `_validate_report_types` check at the currentness entry
point, before recomputation or digest comparison. It requires concrete financial,
Bridge and Readiness report types, validates fee/funds subject and evidence
types, and reuses existing nested evidence/finding/enum and aware datetime
validators. It checks optional digest shapes separately from their content
binding. A tuple/list/string/dictionary cannot impersonate an expiration.
Equivalent timezone-aware representations remain accepted. Full independent
content rebuilding and all current-time validation from the prior Medium fixes
remain intact. The shared codec and historical journal representations are
unchanged; encoded equality alone is not runtime type identity.

Actual verification:

- **48 new synthetic type-boundary cases** cover both original same-digest
  reproductions, expiration impersonations, nested report/evidence/findings/status
  substitutions, coordinated replacements rejected before hashing, equivalent
  aware timezones, exact expiration boundaries and deterministic valid reports.
  Network, credential, storage, authorization and Kill Switch traps are active.
- Financial types/content/trust/evidence/Readiness/Bridge: **631 passed**,
  76 existing dependency deprecation warnings, 3.23s. The previous spendable-cash,
  expiry/revocation and account/order/policy binding tests are unchanged and pass.
- Full regression: **3208 passed**, 2297 existing-family dependency deprecation
  warnings, 98.56s. All **3160 previous tests** preserved.
- Ruff lint and format passed (**124 files already formatted**); diff checks
  passed. AST comparison limits existing production-definition changes to the
  currentness function; the sole added definition is the centralized validator.

Caller-controlled review registries and source labels remain unauthenticated;
currentness establishes supplied-claim consistency only. IMPORTED_UNVERIFIED,
informational READY and the existing SIP/SYNTHETIC execution gates are unchanged.
No ledger/risk/reservation/Kill Switch, SQLite/journal or historical admission
changes. No credentials/.env access, Alpaca request or real execution transport
activation. Full regression uses existing temporary synthetic database fixtures.
Delivery is local only, without push/PR/merge; independent focused re-review is
still required before unconditional merge approval.

## B3-E4A — financial report content consistency repair, 2026-11-09

Started from clean `feature/b3e4a-fee-funds-validation` at
`68ddec8c313d29ae4ca9b0638e8e3923d3a37795`. Independently reproduced both audit
cases before editing production code: replacing assessment funds with zero made
direct Readiness BLOCKED while financial_claims_are_current returned true;
replacing nested FinancialValidation funds and independently recomputing the
altered subject digest also incorrectly returned true. Both new regression tests
failed against that implementation.

The targeted repair adds 17 lines only within financial_claims_are_current. It
retains full current-time fee/funds/approval/applicability validation and also
rebuilds the expected original report from the separately supplied inputs at the
candidate's recorded evaluation time. Type-preserving fingerprints are recomputed
over every actual field of both complete reports, including embedded evidence,
nested FinancialValidation results, findings, expiry and metadata. Candidate
digest strings alone cannot validate substituted contents. Rebuilding the original
snapshot separately preserves legitimate recorded timestamps/TTL and allows an
unchanged report to pass a later currentness evaluation while still valid.

Both original independent scripts now return false for the altered report;
direct assessment of the zero-funds projection remains BLOCKED. No financial
calculations, evidence/readiness models, generic Bridge or trust status were
changed. AST comparison confirms every other top-level financial_evidence node
is unchanged. The original three trust-boundary fixes remain intact: generic
NOT_ASSESSED, imported/unverified reviewer/source claims, no authentication or
dispatch capability, explicit expiry/revocation and no stale funds inheritance.

Actual verification:

- **50 new synthetic content-consistency tests** cover the two original audit
  reproductions, assessment/nested/both replacements, unchanged/recomputed/forged
  digests, fee ceilings, findings/outcomes/provenance, expiry and policy metadata,
  account/order/policy reuse, revocation/missing claims, exact fee-budget/cash
  boundaries, Decimal representation, deterministic replay and later evaluation.
  Hash mutation oracles use the separate test-side encoder. Existing network,
  credential, storage, authorization and Kill Switch traps remain active.
- Financial content/trust/evidence/Readiness/Bridge: **583 passed**, 76 existing
  dependency deprecation warnings, 3.00s. All prior tests are unchanged.
- Complete regression: **3160 passed**, 2297 existing-family dependency
  deprecation warnings, 98.40s. All **3110 previous tests** preserved.
- Ruff lint and format passed (**123 files already formatted**); diff and
  documentation checks passed.

Candidate/report hash equality establishes content consistency with supplied
inputs only. Reviewer identity, authoritative revocation freshness and real
settlement provenance remain unauthenticated. No signatures or in-process
unforgeability are claimed. No new ledger, risk engine, database/journal schema,
reservation, Kill Switch, SIP/SYNTHETIC gate or historical admission change.
No credentials/.env access, authenticated GET, Paper POST or Alpaca call; full
regression uses existing temporary synthetic SQLite fixtures only. Delivery is
local, without push/PR/merge. Independent focused retest is required before merge.

## B3-E4A — explicit financial-claim trust boundary remediation, 2026-11-08

Started from clean `feature/b3e4a-fee-funds-validation` at
`7dbb8348d461c1dc4be23b48bba196c74a47540c`; local main and origin/main both
resolved to `a63e80ac6bdf6ff5e594ad60781d2537ac5b2e47`, also the merge base.
No remote refresh or broker request was performed. The earlier entry below records
the original implementation; this entry supersedes its caller-registry trust and
detached-projection assumptions.

Before changing implementation, independently reproduced all three audit limits:
fee policy, funds claim and review expiry at T+1 still allowed informational READY
through the ordinary Bridge; invented reviewer/source claims could yield READY;
only a fresh full evaluation recognized a supplied revocation. Five initial
regression cases failed against the original code's absent trust/currentness
boundary.

Added FinancialEvidenceReport as a frozen composition of the existing Bridge
assessment and financial validation results. FinancialValidationStatus separates
NOT_ASSESSED (always the ordinary Bridge) from CLAIMS_CONSISTENT_UNVERIFIED and
INCOMPLETE_OR_INVALID. Public JSON and typed properties explicitly expose false
approval/source authentication and trading authorization. IndependentReview is
documented as a legacy-named reviewer claim, not an independently authenticated
review. Settlement labels and hashes likewise remain unverified claims.

Added financial_claims_are_current: all current request/evidence/policy/fee/funds
and reviewer claims must be supplied again. It re-evaluates the full existing
composition, checks original report expiry and exact subject/source/reviewer
bindings, and rejects ordinary reports, expiry, missing/revoked claims and changed
account/order/policy/observation inputs. Missing funds never inherit a prior
projection. An expired projection repackaged in a fresh generic report cannot
pass this boundary. Generic READY remains informational with financial status
NOT_ASSESSED. All status properties describe an assessment snapshot; current
consistency requires reevaluation, never a stored label alone.

The module still cannot authenticate a caller registry or discover omitted
revocations. Replaying old caller claims can establish only supplied-claim
consistency, never authentic approval or settlement. No trusted authority,
signature fiction or unforgeable Python capability is claimed. Real source and
review authentication remain external future prerequisites.

Actual verification:

- **44 new synthetic trust-boundary tests**, with the original 149 financial
  evidence tests and all prior tests unchanged. Coverage includes original expiry
  bypasses, revocation/replay, forged reviewer/source claims, content/period/policy
  changes, account/order reuse, missing funds, exact fee budgets, deterministic
  output, stale data, immutable/redacted reports and zero-capability traps.
- Focused financial/Readiness/Bridge suite: **533 passed**, 74 dependency warnings.
- Relevant financial/Readiness/Bridge/coordinator/HTTP/GET/market suite:
  **1013 passed**, 184 dependency warnings, 23.48s.
- Complete regression: **3110 passed**, 2297 existing-family dependency
  deprecation warnings, 98.68s. All **3066 prior tests** preserved.
- Ruff lint passed; format check: **122 files already formatted**. Diff and
  Markdown checks passed. AST comparison confirms all seven preexisting fee/funds
  arithmetic, applicability, source/review and fingerprint functions unchanged.
- Independent post-fix synthetic reproductions confirmed expiry/currentness
  rejection, generic NOT_ASSESSED, forged claims remaining unauthenticated,
  revocation rejection and omitted funds remaining INDETERMINATE.

No Readiness financial model/codec, risk calculation, database schema/journal,
ledger, reservation, Kill Switch, SIP rule, SYNTHETIC execution gate or historical
admission code changed. No credential/.env access, authentic account capture,
Alpaca request, execution permit, push, PR or merge performed. Full regression uses
existing temporary synthetic database fixtures only. Delivery is a local targeted
remediation; independent focused review is still required before merge approval.

## B3-E4A — offline reviewed fee/funds validation, 2026-11-08

Verified clean Darwin main, origin/main and GitHub main at
`a63e80ac6bdf6ff5e594ad60781d2537ac5b2e47`. Main push CI
[42573631688](https://github.com/liltonyli/AlphaForge/actions/runs/42573631688)
was completed/success for that exact commit. Read the project rules, execution
documents, E4 gap analysis and existing financial evidence, Bridge, Readiness,
risk, storage and coordinator boundaries. Created
`feature/b3e4a-fee-funds-validation` locally.

Added `paper.financial_evidence`: immutable source/policy/claim/review records,
exact context/subject fingerprints, prospective fee and net funds-claim validators,
sanitized non-authorizing diagnostics and an existing-Bridge composition function.
Fee rules require complete explicit category/rate/rationale coverage, supported
account/order/route semantics, independently pinned approval, exact per-category
upward-cent arithmetic and a matching declared total within the intent budget.
No default fee schedule, buffer or inferred zero fee is supplied.

Funds require a separately reviewed independent settlement record with explicit
settled/unlevered/spendable semantics, exact account-capture/context binding,
fresh coverage and expiry. Cash, buying power, initial Paper credit, empty orders
or operator assertion alone cannot establish that contract. Pending transfers,
adjustments, liabilities, order obligations and local cash/fee reserves must be
explicitly zero; unknown values remain missing, and nonzero values block rather
than being netted/subtracted. This is validation of reviewed claims, not a new
settlement calculation, ledger or balance import.

The separately supplied review registry is a trusted caller input, not a signed
authority implemented here. Subject/source hashes and different author/reviewer
strings do not authenticate material, prove independence or establish market
truth. No actual approved policy, account-specific settlement source or authentic
approval registry was obtained. All projections remain IMPORTED_UNVERIFIED.

The composition function replaces legacy fee/funds assertions with newly validated
projections or None, retains missing and independently known blocking findings,
and caps readiness expiry by the supporting policy/claim/review/freshness limits.
Callers must revalidate through this entry point, including after review revocation;
detached legacy projections lack these context/expiry guarantees. Legacy evidence
models, codec, journal hashes/schema, financial risk arithmetic and execution gates
were deliberately left unchanged. No Local inventory reader or runnable CLI added.

Actual verification in the existing locked Python 3.12 environment:

- **149 new synthetic tests**: independent hash/arithmetic oracles; expiry and
  pinned review forgery; unsupported orders/routes/rounding; incomplete categories
  and rates; Decimal extremes; funding substitutions, liabilities and coverage;
  exact 201 versus 200.99 risk boundary; missing funds never READY; capped report
  expiry; imported conditional READY rejected by the existing execution gate;
  immutable/redacted output and legacy codec compatibility. Network, credentials,
  SQLite, durable open, dispatch, authorization and Kill Switch operations trapped.
- Related financial/Readiness/Bridge/coordinator/HTTP/GET/market tests:
  **969 passed**, 184 dependency deprecation warnings, 23.63s.
- Complete regression: **3066 passed**, 2297 existing-family dependency
  deprecation warnings, 98.09s. All **2917 original tests** preserved unchanged.
- Ruff lint passed; format check: **121 files already formatted**.
  Final diff and documentation checks passed.

Consulted official Alpaca fee schedule (October 12, 2026 revision), Paper Trading
and account documentation; sources and external semantic limits are recorded in
PAPER_TRADING. No fee or funds entitlement/account behavior was authenticated.
Real independently defensible funds evidence remains externally blocked, along
with policy applicability approval, local inventory/ownership, SIP evidence,
asset/clock gaps and future authenticated-evidence admission. No independent audit
approval, real Paper readiness or execution permission is claimed.

No credentials/.env access, Alpaca request, network execution, application database
access, reservation change, Kill Switch change, historical admission change,
dependency change, push, PR or merge occurred. Full regression uses its existing
temporary synthetic SQLite fixtures only. Delivery is a local implementation.

## B3-E3 — Paper asset, Market Data quote and clock acquisition, 2026-11-08

Verified clean Darwin main/origin/main at
`982b3a149fce070dc336538a8f731a406cf16dc2` and successful main CI for that exact
commit. Read the project rules, execution design, GET/identity/credential contracts,
bridge, readiness and related tests. Created `feature/b3e3-paper-market-evidence`.
Consulted the official Paper asset, single-symbol latest quote and Paper clock
references on 2026-11-09 UTC; see PAPER_TRADING for source links and mapping limits.

Added `paper.market_evidence` with narrow immutable GET requests, separate fixed
Paper and Market Data transports and an acquisition client bound to one assessment
symbol and explicit SIP/IEX/delayed-SIP feed. Extracted the existing bounded TLS GET
body into a shared private primitive, retaining timeouts, response bounds, TLS,
no-proxy/no-redirect/no-retry behavior and guarded exact JSON. Added host/path/query
pair validation, duplicate/unsupported parameter and control-character rejection.
The old account/order/position request enum and API remain unchanged.

Mapped only supported fields to the existing AssetEvidence, QuotationEvidence and
SessionEvidence. Missing currency/increment, quote sides or broker times remain
missing. No tick/currency, funds or fee assumption is synthesized. Explicit quote
feed/currency request parameters are retained; a 403 stops collection without feed
fallback. Unknown/restricted/invalid source data cannot become ready. Imported
stamps, raw-byte hashes and independent acquisition intervals are preserved.
The in-memory, repr-redacted MarketCapture holds original nanosecond broker strings
and request/clock assumptions; no new readiness model, persistent artifact, codec
or journal schema was added. Existing readiness datetime projections retain their
microsecond limit without silently rounding financial values.

Clock compatibility defaults to UNVERIFIED. A separately explicit acquisition_utc
assumption permits conditional timestamp projection only when exact ordering fits
the capture interval; skew/future samples stay unverified. XNYS-derived current
session bounds are distinct from provider next_open/next_close. Supported next
event and is_open semantics are checked, including weekends, holidays, DST and
early close; contradictions are rejected and collection transitions stay subject
to existing Readiness uncertainty. Fixed a weekend calendar-window end-bound issue
found by the new authored numerical/calendar cases before final verification.

Extended get_compatibility with explicit --include-market-evidence, mandatory feed
and optional declared clock basis. Existing default-offline and broker-only modes
remain intact. Additional reads feed the existing Bridge, while fees/funds/local
inventory stay None. Failed acquisition produces a sanitized FAILED/ERROR result;
valid but missing/unsupported evidence remains INDETERMINATE/BLOCKED. No READY is
accepted, permit issued, Kill Switch changed, local accounting imported or SQLite
opened. Actual extended dry-run returned OFFLINE/DRY_RUN, all NOT_RUN and false
authorization/reconciliation/atomicity flags without credential or identity reads.

Actual verification using the existing locked Python 3.12 environment:

- **170 new synthetic cases**: exact method/host/path/query allowlists, TLS/proxy/
  redirect traps, entitlement failures, no retries/fallback, malformed/duplicate JSON
  and credentials, asset identity/restrictions/missing fields, Decimal precision,
  SIP/IEX/delayed feed separation, original nanoseconds, clock ambiguity/rollback,
  open/close transitions, DST/weekend/holiday/early close, metadata/Bridge mapping,
  public-output/repr redaction and full CLI through fake GETs. Network, private
  loaders, SQLite and execution methods are trapped.
- Related market/compatibility/adapter/readiness/bridge/smoke/identity tests:
  **934 passed**, 182 dependency deprecation warnings, 4.76s.
- Complete regression: **2917 passed**, 2295 dependency deprecation warnings,
  97.02s. All 2747 baseline tests are preserved unchanged; 106 additional warnings
  arise from the new calendar cases in the same existing NumPy/calendar family.
- Ruff lint passed; Ruff format check: **119 files already formatted**.
  `git diff --check`, AST and documentation checks passed.

Updated PAPER_TRADING and PAPER_EXECUTION_DESIGN with source-field attribution,
timestamp/clock assumptions, explicit commands and limitations. No dependencies,
ledger, strategy, SQLite implementation, reservation, execution permit, historical
admission gate or real order backend changed. No .env/authentic credential access,
Alpaca request, order, purchase, persistent authentic capture, push, PR or merge.
Real response shape/field availability, SIP entitlement, broker clock semantics,
skew and independent Astra review remain external requirements. No independent
audit approval, authenticated compatibility or real Paper readiness is claimed.

## B3-E2 — manual Paper GET compatibility checker, 2026-11-08

Verified clean Darwin main, local origin/main and the GitHub main ref at
`7f35258dc983d50f42bd77d44e5c4bc7638a623e`. Main push CI run
[42565696533](https://github.com/liltonyli/AlphaForge/actions/runs/42565696533)
completed successfully. Created `feature/b3e2-paper-get-compatibility` locally.
Inspected the existing smoke/bootstrap/identity lifecycle, GET adapter, observation
and pagination contracts, evidence bridge, readiness, codec and associated tests.

Added `paper.get_compatibility`, a standalone default-offline module. Explicit
`--allow-paper-get`, exact Paper host, the existing private local identity pin and
a bounded canonical existing `(OrderIntent, UTC deadline, ReadinessPolicy)` context
are required before credential loading. There is no UUID/credential CLI argument,
new evidence model, monetary default, HTTP parser, risk engine or execution path.
Default dry-run reads no identity/context/credentials and constructs no client.

Opted-in operation reuses account, explicitly unfiltered OPEN orders and positions
GETs. Returned query scope is checked; bounded traversal must return normally.
Failures stop subsequent reads, preserve prior successes, supply EndpointFailure
and never claim complete pagination. Existing acquisition times, typed records,
raw-page hashes and identity brackets pass unchanged to the bridge; only separate
normalized source fingerprints are derived. Source remains IMPORTED_UNVERIFIED.
Asset, quote, session, fees, reviewed funds and local inventory are all absent;
successful mapping is BLOCKED/INDETERMINATE, invalid evidence ERROR. Unexpected
READY is rejected. Reports contain only fixed diagnostics, missing categories and
false authorization/reconciliation/atomic flags, with no raw captures or secrets.

Added 60 offline tests covering exact wire query parameters, multi-page exhaustion,
truncation/page failures/duplicates/conflicts, missing and unsupported records,
identity and account-bracket failures, stale/changed captures, invalid JSON/numbers,
redaction and post-parse failures, opt-in/default-offline traps, context schema and
unsafe-file rejection, actual CLI integration through fake GET, and refusal of an
unexpected READY. Socket, credential loader, SQLite, DurablePaperCore.open and
execution entry points are trapped; CLI tests substitute synthetic credentials.

Actual verification using the existing locked Python 3.12 environment:

- Related checker/bridge/readiness/adapter/smoke/identity tests: **764 passed**,
  74 dependency deprecation warnings, 2.39s.
- Complete regression: **2747 passed**, 2189 dependency deprecation warnings,
  94.34s; all 2687 baseline tests preserved unchanged.
- Ruff lint passed and format check: **117 files already formatted**.
- AST checks, Markdown fences and `git diff --check` passed. Actual module dry-run
  emitted OFFLINE/DRY_RUN, NOT_RUN checks, INDETERMINATE and false authority flags.

Only the checker, new tests, PAPER_TRADING and this progress entry changed. No
existing implementation/test, dependency, SQLite schema, reservation, Kill Switch,
historical admission or network-write behavior changed. `.env` remains ignored;
its contents and authentic credentials were not accessed. No authenticated Alpaca
request, capture persistence, order, push, PR or merge occurred. A later real GET
still requires independent review, an independently confirmed Paper credential/pin,
explicit context and separate manual authorization. Real response compatibility,
non-atomic completeness and additional asset/quote/session/funds/fee provenance
remain unverified; no independent audit approval is claimed.

## B3-E1 — captured Paper observation evidence bridge, 2026-11-08

Started on clean Darwin main/origin/main at expected baseline
`ba42fdd7dcfe939a7641dddc755228499b651e9a`, after fetching origin/main. Created
`feature/b3e1-paper-evidence-bridge`. Main CI push run
[42562743269](https://github.com/liltonyli/AlphaForge/actions/runs/42562743269)
was independently read as completed/success for that exact baseline. The initial
PR-only workflow lookup returned no runs; the general read-only Actions endpoint
provided the push result. No broker request or credential access was used.

Added one pure `paper.evidence_bridge` module with immutable PaperEvidenceInputs
and PaperEvidenceReport, observation_fingerprint, bridge_paper_observations and
paper_evidence_is_current. It maps existing RemoteSnapshot/Observation records to
BrokerCapture and passes existing asset/quote/session/fee/funds/local evidence
through unchanged. assess_readiness remains the decision/risk/calendar authority;
no second ledger, lifecycle validator, settlement logic or risk engine was added.

An explicit source stamp binds the normalized remote bundle, its query, raw page
hashes and completeness/failure claims. Derived normalized stamps retain original
acquisition times and records. No raw response hash is replaced and no receipt
time becomes a broker event timestamp. Provider/origin, acquisition bounds,
fingerprints and failure records are checked; source failures cannot export an
apparently usable partial bundle. ERROR/BLOCKED/INDETERMINATE findings retain the
existing precedence and source findings remove preliminary success findings.

Imported observations retain IMPORTED_UNVERIFIED. Public source labels, completion
assertions and hashes do not authenticate a capture; this module does not prove
broker origin, historical availability or atomic account consistency. Account and
positions are caller-asserted successful single-response captures; order traversal
requires explicit orders_complete, never the convenience pagination property.
Fees, reviewed spendable cash and local inventory remain separately attributed
assertions. No fee, price, available capital, asset currency or clock alignment
is inferred from a successful GET. Existing orders, positions, adjustments and
local reservations block the first-order scope rather than guessing hold overlap.

Added 103 synthetic tests covering mapping through the actual read-only adapter
with fake GETs, identity/restriction failures, absent evidence, truncation/query
scope, failures/duplicates, existing inventory, reservations, fee/funds/quote
semantics, independent $201 risk boundary, DST/holidays/early close and session
transitions, invalid numerics, unchanged event times, timezone-equivalent hashes,
independent fingerprint encoding, prior codec compatibility and expiry/context
changes. Network, real HTTP transport, credential loader, SQLite, permit issuance,
dispatch and Kill Switch methods are trapped. Detailed inputs remain private
typed data; diagnostic JSON/repr contain fixed labels and hashes only.

Verification on the final source using Python 3.12 / the existing locked environment:

- Focused bridge, readiness, HTTP coordination and single-order coordination:
  **590 passed**, 74 dependency deprecation warnings, 20.70s.
- Complete regression: **2687 passed**, 2189 existing-family NumPy/calendar
  deprecation warnings, 95.21s. All 2584 baseline cases remain unchanged; the
  additional 23 warnings come from the new calendar scenarios.
- Ruff lint passed; Ruff format check: **115 files already formatted**. AST,
  whitespace, file-size, Markdown fences and local-link checks passed. The diff
  is restricted to the new bridge/tests and these three documentation files.
  `.env` remains ignored/untracked; its contents were never opened. No
  independent audit approval is claimed.

Updated PAPER_TRADING and PAPER_EXECUTION_DESIGN with field attribution, normalized
versus raw hashes, timestamp semantics, completion assertions, non-atomicity and
external blockers. No existing implementation or tests were changed. No SQLite
schema/codec tag, local state write, Kill Switch operation, permit, production
network wiring or historical admission change. No credentials/.env, actual
Alpaca call, authenticated Paper test, order, push, PR or merge. Actual broker
acquisition/identity, additional asset/quote/clock normalization, reviewed funds
and fee provenance and an Astra adversarial review remain outstanding.

## B3-D5 — journal timestamp-domain compatibility repair, 2026-11-08

Started on clean feature/b3d5-paper-execution-integration at audited remediation
`7862690577d0306a9f3b256b47ab7d81dbd2db76`. Added the original independent legacy
scenario as a regression before changing source: broker updated_at 16:00:00,
legacy GET received 16:00:02, consistent new GET received 16:00:03. It failed with
POTENTIALLY_SENT / protocol quarantine despite unchanged broker evidence.

Added a closed `HTTPAttemptV2` codec tag within the unchanged SQLite-v2 profile.
Original HTTPExchange and V1 HTTPAttempt encodings, hashes, snapshot fields and
validation outcomes replay unchanged, including already recorded hard faults.
New V2 observations bind each prior projection by event ID to its retained HTTP
source and compare exact broker updated_at nanoseconds. Legacy occurred_at is
validated as receipt time, never relabeled as a broker event. New projections
retain broker event time. A six-line protected hook preserves the default fake
chronology predicate; HTTP specializes only event ordering, reusing the existing
identity, lifecycle, quantity and monetary-evidence validator. No parallel ledger
or lifecycle model was added.

PAPER_TRADING now explicitly distinguishes local handoff_at, acquired_at/receipt,
broker submitted_at, broker updated_at and BROKER payload at/recording sample.
Broker/local comparisons require authored SHARED simulation scope; UNVERIFIED
observations remain uncertain. Neither recording/acquisition samples nor a recent
GET manufacture a missing broker event time. Required missing broker timestamps,
unknown codec tags and inconsistent source bindings still fail closed.

An independent temporary reproduction executed the original `950cf66` writer and
compared readers from audited `7862690` and this repair. Before: ERROR /
POTENTIALLY_SENT with protocol fault. After: BROKER_CONFIRMED with no protocol
fault; overall INDETERMINATE correctly retained restart freshness requirements.
Both were reopened three times. Original journal rows/payloads/digests were not
rewritten; order/client identity, key, cash 200 and fees 1 survived, with no new
POST and Kill Switch on. The supported valid older data is usable, not merely
decodable. Already recorded V1 protocol faults remain inspectable/fenced and are
not silently cleared by replay or a later V2 query; fault-removal migration is
outside this repair.

Final verification with Python 3.12.16 / existing locked environment:

- Added **33 cases**; HTTP coordination now has **149 cases**. Covers original
  receipt/event mismatch, unchanged/later updates, exact duplicates, nanoseconds,
  actual event/fill/lifecycle regressions, changed payload/identity/submission,
  missing required timestamps, UNVERIFIED provenance, valid partial/cancellation
  progressions, mixed formats, V1 failure replay and unknown version rejection.
- Relevant HTTP/single-order coordination, durable execution and fake execution
  suites: **535 passed**, 3 existing dependency warnings, 23.59s.
- Complete regression on final source: **2584 passed**, 2166 existing NumPy/
  calendar deprecation warnings, 94.68s. All previous 2551 cases remain. Only two
  old exact-type assertions were updated for the new V2 writer tag; their safety
  assertions and all other original test/fixture ASTs remain unchanged.
- Two actual child-process exits (47), after mixed-format BROKER commit and before
  DONE commit, each recover three times. Confirmation remains coherent, old
  journal prefixes unchanged, reservations intact, no protocol fault, no restored
  permit and zero backend calls during recovery. Existing interrupted/corrupted
  journal tests and the two prior Medium reproductions remain passing.
- Ruff lint/format, diff whitespace, local documentation links/fences and scope/
  size checks passed. `.env` remains ignored/untracked; contents were not read.
  Synthetic tests retain network, real wire backend and credential-loader traps.

No DurableExecutionCore/StateStore implementation, risk/ledger/strategy code,
historical execution gate, broker endpoint or credential flow changed. No
terminal reservation release, settlement/balance import, automatic retry or
automatic Kill Switch disablement. Real broker clock alignment, clock resets/
corrections, external authentication and account-wide fencing remain unsupported.
Independent Astra review of the V2 boundary and mixed replay is still required;
test results do not constitute that approval.

## B3-D5 — HTTP recovery audit remediation, 2026-11-08

Started on clean Darwin feature/b3d5-paper-execution-integration at audited commit
`950cf66c6fd18114dda101a4d700901f9a1fe939`. Scope is the two independently confirmed
Medium findings; no subsequent phase, network activation or real broker access.

Reproduced both defects before implementation with three failing test cases:
dispatch and refresh handling timeouts returned uncertainty but failed repeated
open with StorageError; the first recovery GET with submitted_at one second
before the retained handoff incorrectly returned BROKER_CONFIRMED.

Added immutable HTTPAttempt evidence with explicit response-processing versus
post-response handling failure and an authored FakeClockDomain. A received valid
response is preserved even when handling fails; inherited lifecycle validation
retains its facts without trusting the confirmation. Safe processing failures
use fixed uncertain diagnostics, never exception text. Both paths now reach the
existing BROKER transaction with the exact clock trace, allowing private replay
without caller HTTP code. Invalid acquisition clocks and persistence failures
fence the operation and leave recovery at the last committed boundary; no replay
integrity, state or checkpoint comparison was suppressed.

Applied handoff/submitted_at causality to first GETs as well as POSTs under the
explicit SHARED simulation clock. New projections use broker updated_at, with
exact nanosecond boundary checks before the datetime view, and retain receipt
time separately. UNVERIFIED observations cannot confirm; a new coherent shared
observation can resolve supported uncertainty without rewriting old labels,
repeating POST, restoring permits or disabling Kill Switch. Identity, quantity,
average, terminal/partial lifecycle and unsupported-state checks remain active.

Schema v2/profile and the original HTTPExchange encoding are unchanged. Existing
valid unwrapped records remain replayable; new typed envelopes are a closed codec
extension, not a migration. An independent temporary reproduction used the actual
audited-commit writer to create an original-format database (including GET event
time different from receipt time): three opens with the new reader passed, and
all original journal payloads/digests remained byte-for-byte unchanged. Journals
already made unreplayable by the old exception bug and old causally contradictory
confirmations are not silently repaired or declared safe.

Final verification on frozen source, Python 3.12.16 / existing locked environment:

- The three original failing regressions now pass. Integration suite contains
  **116 cases**, including **42 new cases**; all original test/fixture/Setup ASTs
  remain unchanged. Covers processing/construction exceptions, rejected malformed
  result types, failed clock/BROKER commits, exact nanosecond boundaries, both
  clock domains, legacy compatibility and retained lifecycle/financial facts.
- Relevant HTTP coordination, single-order coordination, durable execution and
  fake execution suites: **502 passed**, 3 existing dependency warnings, 18.23s.
- Complete final regression: **2551 passed**, 2166 existing NumPy/calendar
  deprecation warnings, 89.16s. All original 2509 cases remain intact.
- Two new real-process interruptions exit immediately after the failed-handling
  BROKER commit, one for dispatch and one for query. Three opens each preserve
  the client key, cash **200**, fees **1**, uncertainty and Kill Switch. No replay
  calls the supplied backend or restores a permit. Existing A-G crash tests pass.
- Unknown/extra/wrongly typed/truncated envelope encodings and existing journal,
  checkpoint and schema corruption tests reject. Genuine corruption is not
  converted to ordinary broker uncertainty.
- Ruff lint and format passed (113 Python files); diff whitespace, balanced
  Markdown fences, changed-file scope/size and source review passed. `.env` is
  ignored and untracked; its contents were not accessed. Socket, HTTPS, real wire
  backend and credential-loader traps remain in the synthetic tests.

Changed only HTTP coordination/models, closed codec registration, integration
tests and the three execution/progress documents. No DurableExecutionCore or
StateStore implementation, ledger, risk, strategy, reservation, Kill Switch,
historical execution admission or broker networking code changed. SQLite still
does not transact atomically with a transport. Account-wide fencing, real broker
clock alignment, authenticated observations, fee/settlement imports and real
Paper execution remain unsupported. Independent targeted Astra re-review is
required; this implementation does not assert independent approval.

## B3-D5 — durable single-order fake HTTP integration, 2026-11-08

Started on clean Darwin main `8d3156d09b118a92697a12956441491cb1be9fc5`, matching
the freshly fetched origin/main. Main push
[CI 42552035483](https://github.com/liltonyli/AlphaForge/actions/runs/42552035483)
completed successfully. The specialized workflow query filters to PR events;
the general read-only GitHub API query independently confirmed this push run.
Created feature/b3d5-paper-execution-integration locally.

Added HTTPPaperCoordinator, exact FakePaperHTTP scripted test seam and immutable
HTTPExchange evidence. Reused readiness, exact binding/consent, opaque permits,
the existing monetary risk oracle, lifecycle validation and SQLite-v2 journal.
Small protected hooks support profile-specific playback/context while default
fake-only transport restrictions remain. The new offline-single-order-http-v1
profile cannot silently open or migrate old profiles. The closed codec adds typed
HTTP evidence/enums only; previous encodings and records remain compatible.

The inherited final authorization/stop gate still runs after blocking transport
locks and durable declaration. The concrete fake sent-list append linearizes
handoff. Safe HTTP facts/raw hashes enter BROKER/checkpoint before final lifecycle
validation; unsafe raw bodies, error text and dummy credentials are not persisted.
No HTTP average price is promoted to an exact fill amount or fee. Positive fills
and terminal outcomes keep financial uncertainty and full original reservations.
Historical broker quantities/identity/averages/timestamps cannot silently regress.
Matching HTTP fields, fake confirmation, durable DONE and execution permission
remain separate claims.

Restart invalidates permits, keeps Kill Switch on and never dispatches or invokes
the supplied fake HTTP server during replay. Explicit client-ID GET is possible
after a declaration without handoff proof; even a matching query cannot invent
that proof. Retained genuine fake receipts can support open zero-fill timeout
recovery. 404, stale/failed queries and uncertain submissions never permit retry.
Contradictory or unsupported evidence remains quarantined. One accepted intent
per canonical database lifetime remains the supported financial/ownership scope.

Verification uses Python 3.12.16 and the existing locked environment:

- Final new integration suite: **74 passed**, 3 existing dependency warnings,
  4.72s. Covers seven crash windows, three actual child-process exits, repeated
  restart, 404/timeout, lost accepted responses, incomplete financial evidence,
  contradictory histories, SQLite failure/corruption, profile isolation, copied
  registrations, concurrent stop/revoke/policy/owner changes and duplicate work.
- Relevant existing execution/reconciliation plus then-current integration tests:
  **887 passed**, 3 existing warnings, 13.77s. The final two additional integration
  cases are included in the final focused and complete verification.
- Complete final regression: **2509 passed**, **2166 warnings**, 85.10s; all
  original 2435 tests remain intact. Warnings are existing exchange_calendars /
  NumPy generic-timedelta deprecations, including two triggered by the new suite;
  none suppressed. An initial full run caught a missing import in a new test;
  after correction the final focused and complete suites passed.
- Ruff lint and format passed for all 113 Python files. AST, local Markdown links/
  fences, diff whitespace, changed-file size and credential-pattern review passed.
  `.env` remains ignored and untracked; its contents were not read.
- Synthetic tests trap sockets, HTTPSConnection, the private real wire primitive,
  public real backend and credential loader. Persisted SQLite bytes/decoded JSON
  were independently checked for recoverable mixed-escaped dummy secrets. No real
  credential, authenticated Alpaca call, network execution or actual order.

No financial ledger, risk core, historical admission, read-only adapter, existing
HTTP implementation, dependencies or previous tests changed. No network activation
flag/CLI, automatic settlement, balance import or reservation release. Local
canonical-file exclusion is not account-wide fencing, backup/rollback protection,
cross-host coordination or exactly-once broker execution. Real Paper activation,
authenticated evidence, broker clock/fee/settlement semantics and operating
procedures remain unverified prerequisites. No independent D5 approval is claimed.
Recommended Astra High review: protected-hook isolation and schema replay;
last-chance authorization/stop ordering; seven crash windows and failing commits;
handoff versus HTTP/durable evidence; 404/no-resend; sticky contradictory history;
partial/terminal financial uncertainty; copied-state and same-user limitations.

## B3-D4 — isolated Paper HTTP protocol, 2026-11-08

Started on clean Darwin main `aba153daf0459b4cfce0006ac350f4a195469407`, matching
local origin/main and the separately fetched GitHub main branch. Main push
[CI 42546765622](https://github.com/liltonyli/AlphaForge/actions/runs/42546765622)
completed successfully. Created feature/b3d4-paper-http-transport locally.

Implemented frozen exact Paper order/request/config/evidence/result contracts,
disabled public HTTP transport, private dormant fixed-origin stdlib TLS primitive,
and a serialized concrete synthetic HTTP client. Scope is whole-share simple
Limit/DAY buy, POST /v2/orders and GET /v2/orders:by_client_order_id only. Official
Alpaca documentation was checked 2026-11-09 UTC; see PAPER_TRADING.md for sources.
Existing guards/OrderView/Decimal/time parsers are reused without edits. No new
ledger, risk engine, broker lifecycle state machine, dependency or database schema.

The public backend is disabled unconditionally, including queries; no production
enable flag, implicit credential loading, CLI or durable integration exists.
The private wire function is used only under mocked HTTPSConnection in tests.
It is not a same-process Python sandbox or an authorization boundary. No actual
Alpaca request, credential read, real order, paid service, push or PR occurred.

Duplicate IDs, conflicting payloads and observed broker identities fail closed.
Local ID claims survive all outcomes in that client, including 404 lookup and
timeout. There is no automatic retry. HTTP progress applies only to that request,
not a prior order; observations cannot become durable confirmation or permission.
Unknown/replacement states and stale evidence remain explicit uncertainty. Account
ownership is not proved by an order payload; fees and exact fill totals are not
fabricated. Local caches remain volatile and cannot replace durable coordination.

Actual verification (Python 3.12.16, existing uv.lock, no dependency changes):

- Initial protocol tests: 151 passed; subsequent isolation tests: 174 passed.
- Related paper/readiness/reconciliation/adapters: 1387 passed, 55 existing warnings,
  14.84s. After adding four closed fault-classification cases, final new suite:
  **178 passed**, 1 existing warning, 0.54s.
- Complete regression before the final four cases: 2431 passed, 2164 warnings,
  79.72s. Repeated the complete suite for the final code: **2435 passed**,
  **2164 warnings**, 79.58s; all original 2257 tests remain intact.
- Ruff lint and format checks passed for all 110 Python files. Warnings remain
  existing exchange_calendars/NumPy generic-timedelta deprecations; none suppressed.
- Independent synthetic script: exact 2-share/100.25 payload, mixed literal/Unicode
  dummy credential detection, duplicate suppression and disabled network checks
  passed under socket/HTTPS traps. No real credentials or network calls.
- AST isolation, Markdown local links/fences, diff whitespace and staged-file review
  passed. Only the two new modules, one new test file and three requested documents
  changed. No source/tests from previous phases, dependencies or data changed.

Independent Astra High review should prioritize: default-disabled entry points
versus deliberate private-function calls; fixed TLS origin/method/path and redirect/
proxy rejection; credential/error safety; duplicate/404/timeout request scope;
account/broker/payload identity binding; stale/non-atomic clock semantics; and proof
that HTTP observations cannot become permits, durable confirmation or financial
release. No collaborator approval is claimed. Real broker compatibility, durable
HTTP recovery, ownership and actual dispatch authorization require that separate
review and a later explicitly authorized implementation phase.

## B3-D3 — durable single-order offline coordination, 2026-11-08

Started on clean macOS main `a7304cb94757499bc3ffb2b737e20da85b46866a`, matching
local origin/main and the GitHub main branch. Main push
[CI 42541243032](https://github.com/liltonyli/AlphaForge/actions/runs/42541243032)
was completed/success. Created `feature/b3d3-paper-coordination` locally.

Implemented PaperCoordinator, frozen exact-order/readiness/policy/ownership binding,
explicit scoped operator approval and redacted non-authorizing operation reports.
It composes a private DurableExecutionCore subclass and reuses the existing risk
oracle, stable keys/client IDs, opaque permit registry, reservations, lifecycle,
SQLite transactions and interrupted replay. Existing defaults retain their profile
and behavior; narrow adapter acceptance/dispatch hooks support additional checks.
The closed codec explicitly handles the new evidence contracts. Invalid nested
inputs are validated before START, preserving replayability of rejected requests.

SQLite schema remains v2 with strict profile offline-single-order-coordination-v1;
there is no migration or new financial ledger/state machine. One accepted attempt
per database is the conservative initial scope. Exact duplicate requests read the
existing binding/result, conflicting/new keys block. Handed-off reservations remain
fully held after fills/cancel/rejection. Only a proven unsent denial can release an
unsent shadow reservation. No automatic consent, rearm, retry or balance import.

Readiness is captured for a killed, flat/zero-inventory account. Its exact managed
local preparation and explicit rearm are the only supported differences afterward.
Actual risk cash/headroom/quotes must match the evidence; the own reservation is
booked once by the existing core. Final scope/expiry/context checks run after
dispatch locks and SQLite latency, with a fresh clock sample after evidence work.
Restart invalidates all permits, increments ownership epoch and requires compatible
fresh synthetic baseline and explicit operator actions. Old readiness is never
extended. Imported-unverified input cannot authorize even this simulated path.

Targeted tests cover A–G, six actual process exits, repeated restart, malformed and
contradictory responses, partial/cancel duplicates, exact cash/fee boundaries,
permit replay/scoping, stop/revocation/owner/context races, lock/validation latency,
profile/clone/lock isolation, SQL rollback, commit failure and unsafe nested data.
Final verification against unchanged implementation source:

- **101 new coordination cases**, including six actual child-process exits and
  two repeated opens per crash case; no existing test files/assertions changed.
- Focused new suite: **101 passed, 3 warnings, 5.00 seconds**.
- Coordination plus existing readiness/durable/fake/core/read-only/reconciliation
  regressions: **1213 passed, 55 warnings, 15.37 seconds**.
- Full offline suite: **2257 passed, 2164 warnings, 81.25 seconds**, preserving
  all 2156 existing tests. Commands used the committed environment/lockfile with
  `PYTHONPATH=src uv run --offline --no-sync python -m pytest -q`. Warnings remain
  the existing exchange_calendars/NumPy generic-timedelta deprecations, with two
  additional calendar occurrences from coordination tests; no suppression.
- Ruff lint/format passed (**107 Python files**). Nine-file scope, no existing
  test edits, unchanged risk/ledger/historical gates/lockfile, whitespace,
  new-file size, private-key marker and documentation links/fences were checked.
- Independently authored 3-share example: 3*87.50 = **262.50** cash reserve plus
  **1.25** fee reserve, unchanged **1000** synthetic account cash, one fake send,
  restart killed and old permit rejected. Network/credential traps were active.

An initial new fixture incorrectly put budget in cash instead of buying power,
and used a renewal timestamp preceding the local Mock event. These test-input
errors were corrected; no existing validation/assertions were relaxed. Additional
implementation checks prevent delayed preparation from creating an unbound
reservation and keep failure diagnostics exact under a low Decimal context.

Deployment is restricted to a trusted Mac/operator and canonical account/database.
No account-wide fencing of independent databases, restored backups or hostile
same-user changes is claimed. Real broker acquisition, credentials, HTTP writes,
real Paper execution, terminal accounting release and distributed coordination
remain unavailable. Independent Astra audit is required before PR approval.

Recommended independent review: exact binding/approval/nonce ownership and expiry;
the managed own-reservation exception versus double counting; final-lock and clock
ordering (including preparation/calendar latency); profile/codec/replay isolation;
A–G with failed commits/malformed evidence; restart permit invalidation and sticky
quarantine; truthful error/unknown diagnostics; and absence of network capability.
No credential files, broker API calls, real orders, push, PR, merge or next phase
were part of this work.

## B3-D2 audit remediation — session observation and complete findings, 2026-11-08

Started clean on macOS branch `feature/b3d2-paper-readiness` at audited commit
`3a44aefa3ec29d699b0db7cb25a3b2395d5ffe8d`. The Medium session-boundary finding
and Low diagnostic-completeness finding were reproduced before production edits:
four new regression cases failed, with pre-open evidence incorrectly yielding READY
and the three known-blocker/missing-field cases yielding only INDETERMINATE.

SessionEvidence now requires an explicit observation instant and typed clock basis.
Acquisition-clock observations must lie within their capture intervals. The
evaluator checks observation and evaluation separately against XNYS. Definite
state contradictions block; open/close, early-close and New York date transitions
during acquisition are indeterminate; missing/unverified clocks cannot support
READY. Incompatible observation intervals/schedules are errors. This does not
authenticate imported clocks or presume synchronized vendor timestamps.

Independent safety fields now retain known restrictions, unresolved work,
reservations and other supported contradictions alongside missing-field findings.
ERROR > BLOCKED > INDETERMINATE > READY precedence and deterministic fixed-code
reporting are preserved. Monetary comparisons do not invent missing currency or
unsupported fee semantics. Fingerprint domain paper-readiness-v2 binds the new
session fields; old reports need explicit reevaluation. No storage migration.

Using the original independently authored synthetic audit inputs against the old
and new evaluator confirmed READY -> BLOCKED for the pre-open claim and
INDETERMINATE -> BLOCKED (with missing findings retained) for all three diagnostic
cases. The sole existing fixture update supplies the new explicit session fields;
existing assertions and risk behavior are preserved.

Final verification against unchanged implementation source:

- **64 added cases**, preserving all original readiness assertions (42 test
  functions verified unchanged by AST comparison) and all 2092 baseline cases.
  Coverage includes boundary/DST/early-close/date transitions, clock ambiguity and
  precision, independent quote/session freshness, combined known blockers and
  missing fields, expiry and no implicit execution authority. The existing
  synthetic input fixture supplies the two newly required session fields.
- Focused readiness/core/fake suite: **500 passed, 53 warnings, 1.68 seconds**.
- Full offline regression: **2156 passed, 2162 warnings, 75.10 seconds** using
  `PYTHONPATH=src uv run --offline --no-sync python -m pytest -q` with the existing
  environment and committed lockfile. Warnings are existing exchange_calendars/
  NumPy generic-timedelta deprecations, including 36 additional occurrences from
  the new calendar cases; none were suppressed.
- Independent baseline/current risk comparison: **1296 combinations**, identical
  allowed/fixed rejection outcomes. The risk/core source is unchanged in this fix.
- Ruff lint/format passed (**104 Python files**); whitespace, six-file scope and
  documentation relative-link/fence checks passed.

Changes are confined to readiness implementation/models/tests and these three
documents. No credentials, Alpaca calls, SQLite or reservation/order/Kill Switch
mutations, financial ledger or historical-admission changes, push, PR or merge.
Independent re-review is still required; implementation tests are not audit approval.

## B3-D2 — offline Paper evidence and readiness contracts, 2026-11-08

Started clean on macOS main `3aafad1c53ed4ffbd89e5ef94958bef6fba74c2b`, with local
origin/main and GitHub main verified at the same commit. Main push
[CI 42476284754](https://github.com/liltonyli/AlphaForge/actions/runs/42476284754)
was completed/success. Created `feature/b3d2-paper-readiness` locally.

Implemented frozen readiness/evidence records and a pure, no-I/O assessment with
READY_FOR_FUTURE_AUTHORIZATION / BLOCKED / INDETERMINATE / ERROR. Reports bind
the exact expected account, intent, policy, scope, timestamps, local revision and
capture/provenance claims through the existing type-preserving reconciliation
fingerprint. Reports remain non-atomic and non-authorizing; implicit truth-value
use is rejected. Freshness checks reevaluate current inputs and original expiry.

The deliberately narrow supported scope is a single simple whole-share USD
limit/DAY buy on a flat account with complete unfiltered OPEN-order observation,
no outstanding/unresolved local work, no adjustments and explicit zero reserves.
It requires a killed/recovered local inventory claim, active unrestricted account,
supported asset/tick evidence, fresh attributed SIP quotation, XNYS-consistent
regular session, explicit fee bound and independent settled/unlevered spendable
cash evidence. No cash, settled-funds or fee defaults are inferred. Nonzero holds
block instead of guessing overlap with broker buying power. Equal capture brackets
and bounded collection only support explicitly accepted non-atomic scope.

Extracted existing projection arithmetic into pure `paper.risk.check_projection`
for reuse by readiness and OfflinePaperCore. Original arithmetic and core guards
are preserved; there is no new ledger, lifecycle, balance import or reservation
mutation. No changes to durable storage, Fake execution, read-only HTTP, broker
integration, historical admission, dependencies or lockfile are required.

Evidence objects are synthetic or imported-unverified claims, not authenticated
captures. Additional asset/session/fee/funds fields are normalized contracts, not
implemented vendor-response parsers. Missing externally supported settlement,
price-increment or fee semantics cannot be fabricated from existing GET fields.
READY only describes provided scoped predicates; future trusted acquisition,
ownership, durable dispatch, operator consent and transport remain separate gates.

Final verification against frozen implementation source:

- **173 new readiness cases**, with independent authored 201 versus 200.99 cash/
  fee boundaries, conservative ask/premium checks, every missing evidence source,
  explicit settlement/fee provenance, source relabeling, identity and restrictions,
  duplicates, scope/pagination, reserve overlap, expiry/policy/context changes,
  XNYS DST/early-close/holiday/weekend checks, Decimal adversaries and no-I/O traps.
- Readiness plus existing durable/fake/core/read-only/reconciliation tests:
  **1048 passed, 17 warnings, 9.77 seconds**.
- Full offline regression: **2092 passed, 2126 warnings, 75.22 seconds**, preserving
  all 1919 existing cases without editing their assertions. Warnings remain the
  existing exchange_calendars/NumPy generic-timedelta deprecations; the new calendar
  cases exercise 16 additional occurrences, without suppression.
- Independent baseline-versus-extracted-risk comparison: **1296 combinations** of
  buy/sell, quantities, cash, marks, holdings, pending buys/sales/partial fees and
  limits returned identical allowed/fixed rejection outcomes.
- Ruff lint and formatting passed (**104 Python files**). `git diff --check`,
  documentation checks and scoped review passed. Commands used the committed
  environment with `PYTHONPATH=src` and `uv run --offline --no-sync`; no dependency
  or lockfile changes/downloads were required.

The evaluation revalidates nested immutable inputs, and an explicit test proves
a READY report cannot serve as a FakePermit, submit or disable Kill Switch.
Network, credential loader and SQLite connection traps guard all new tests. No
credentials, Alpaca calls, SQLite writes by the assessment, actual orders, push,
PR, merge or subsequent execution phase occurred.

Independent Astra review should focus on: conditional versus authenticated READY;
strict scope/identity/completion validation; non-atomic intervals/brackets and
expiry; settled-cash/fee provenance and reserve overlap; numerical equivalence
of extracted risk rules; public report forgery/serialization never conferring a
capability; and absence of storage, transport, Kill Switch or historical admission
mutation. Real acquisition binding, account ownership, durable dispatch, terminal
balance synchronization and a Paper write transport remain future work.

## B3-C audit remediation — interrupted malformed responses, 2026-11-08

Started clean on `feature/phase3bb3c-durable-execution` at audited commit
`66686e8561591844deb77caca2b4dc6b668356e4`. The independent Medium finding was
reproduced before editing through both dispatch and refresh: a crash after BROKER
commit and before validation made two successive opens raise StorageError, with
one fake send and unchanged 200+1 reservations. Two targeted regression cases
failed against that implementation before the correction.

The interrupted reducer queued a validation clock for a malformed response whose
type check returns before sampling the clock. The unused clock failed the replay
assertion. Malformed outcomes now have an explicit closed versioned response tag;
legacy schema-v2 None markers remain supported without rewriting journal bytes or
hashes. Unknown encodings remain storage corruption. Interrupted replay supplies
clock evidence only to typed, nonquarantined observations. No exception suppression,
acknowledgment fabrication, reservation release or resend is introduced.

40 new offline cases cover dispatch/query interruptions before confirmation, invalid
objects and invalid typed responses, three consecutive restarts, preserved IDs/keys
and 200+1 reservations, legacy completed/interrupted records and original hash
prefixes, accepted/rejected/replacement responses, unknown types/tag versions even
with recomputed hashes, and failure before/after the repair commit. Independent
stdin reproductions now recover both original cases on three consecutive opens as
MALFORMED/POTENTIALLY_SENT, with Kill Switch on and one original fake send only.
Existing crash-window A-G and corruption tests remain in the validation scope.

Final verification against frozen implementation source:

- Durable execution: **119 passed, 1 existing warning, 4.66 seconds**.
- Combined durable/fake/core/read-only/reconciliation: **875 passed, 1 existing
  warning, 8.96 seconds**.
- Full offline regression: **1919 passed, 2110 existing warnings, 73.82 seconds**,
  preserving all 1879 prior tests. The warnings remain the existing
  exchange_calendars/NumPy generic-timedelta deprecations, without suppression.
- Ruff lint and format passed (**100 Python files**), as did `git diff --check`,
  Markdown fence checks and review of the exact four changed files.

The independent original dispatch and refresh reproductions also passed with
actual child-process `os._exit` immediately after the malformed BROKER commit:
three subsequent opens each returned inspectable quarantine with zero replay
sends and full 200+1 reservations. Unknown tag/type/version records with independently
recomputed hash chains were rejected on repeated opens without modifying DB bytes.
Supported legacy None records retained their original header/journal/hash prefix.
Repair commit failures before or after persistence remained safely recoverable.

Commands used the committed environment via `PYTHONPATH=src`,
`UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache uv run --offline --no-sync` and the
existing Ruff executable; no dependency or lockfile changes were needed. Changes
are limited to durable execution response/replay, its tests and documentation.
No credentials, network, historical admission, ledger, strategy, risk implementation
or real execution integration is involved. Local single-instance/filesystem and
no-balance-import limitations remain; quarantine cannot be cleared by a plausible
later query. Independent review of this repair is required before PR #16 approval;
no new external approval is claimed, and no push, PR, merge or B3-D/E implementation
was performed.

## Phase 3B-B3-C — durable offline execution integration, 2026-11-08

Started on clean macOS main `cd76da316b82ab7c12282a9ce5f65f012032c1a4`, fetched
origin/main at that same commit and created `feature/phase3bb3c-durable-execution`.
The main push CI [run 42471330238](https://github.com/liltonyli/AlphaForge/actions/runs/42471330238)
was completed/success. This milestone is strictly offline and creates no Paper
network execution path or trading authorization.

Implemented `DurableExecutionCore` and operator-retained `ExecutionBinding` using
the existing fake adapter, `DurablePaperCore` risk checkpoint representation,
StateStore and exact typed codec. There is one existing risk/reservation oracle;
no second ledger or new economic lifecycle machine. Changes to existing runtime
modules are limited to a no-op pre-dispatch persistence seam before final checks,
shared checkpoint capture, additional closed codec types, explicit v2 SQLite
profile selection and public exports. Legacy v1 storage/replay remains unchanged.

Acceptance commits intent/key/client identity, reservation and checkpoint together.
Dispatch commits its consumed attempt before handoff, then resamples the clock and
rechecks authorization, owner, session, policy, freshness and priority stop. Safe
raw response evidence commits before validation. Completed and interrupted commands
are replayed and compared to journal checkpoints/order rows; replay uses a private
fake, never the caller's external fake broker. SQLite and transport are not atomic.
An interrupted dispatch without response evidence remains POTENTIALLY_SENT with
full reservations. An interrupted query with no committed observation retains prior
facts but becomes uncertain. Captured unvalidated responses are validated during
recovery. A repair is itself journaled and tested across further restarts.

Restart advances the local incarnation, invalidates old opaque permits, preserves
consumed consent IDs, enables Kill Switch and requires compatible fresh snapshots
and explicit operator rearm. Stop/revoke/context/owner controls latch before waiting
for the writer; pending stops cannot be cleared by rearming. Query-only uncertainty
can resolve using supported matching fake evidence, never by blind submission.
Unknown exact handoff requires the retained concrete fake's actual matching sent
record; if the fake broker was lost in a process crash and no receipt survived,
the order stays unresolved. Any fill/terminal/protocol/replacement activity retains
full cash/share/fee reservations; balance import and automatic release are absent.

79 new offline cases cover every requested crash window, five real child-process
`os._exit`/SQLite rollback scenarios, duplicate keys and sends, concurrent capacity,
stop/revocation/context/owner changes, transaction latency past authorization expiry,
pre-handoff acknowledgements, malformed replies, Decimal/quantity boundaries,
contradictory/unverified observations, coherent partial/cancel/duplicate histories,
interrupted quarantine, schema/profile corruption, file ownership/path conflicts,
copied-path rejection, old permits, fresh-input gates and safe diagnostic output.
Numerical assertions independently check 200+1 and 300+1 reservations, and exact
99.123456+99.765432=198.888888 gross notional with .10+.10=.20 fees; observations
do not book those amounts again or release original risk capacity.

Final verification against frozen source:

- New durable execution tests: **79 passed, 1 existing warning, 3.27 seconds**.
- Combined durable/fake/core/read-only/reconciliation tests: **835 passed,
  1 existing warning, 7.38 seconds**.
- Full offline regression: **1879 passed, 2110 warnings, 72.60 seconds**, preserving
  all 1800 original tests unchanged. Existing exchange_calendars/NumPy generic
  timedelta deprecations remain unsuppressed.
- Ruff lint and format passed (**100 Python files**); documentation local links,
  fenced blocks, changed-file scope/size/private-key markers and `git diff --check`
  passed. `.env` was checked as ignored without opening it; no database/evidence
  artifact or existing test modification is included.

The first full run had 1877 passes and one provenance-integrity failure because
implementation source was edited during that run; that guard was not weakened.
The successful final run used
`PYTHONPATH=src UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache uv run --offline --no-sync python -m pytest -q`.
All verification uses `PYTHONPATH=src` explicitly: the
initial local environment contained an older noneditable package, and macOS hidden
flags on editable `.pth` files make implicit import resolution unreliable here.
The project was rebuilt using only existing offline uv cache; no dependency/lockfile
or CI configuration changed, and no new package download was performed.

Limitations: canonical single-instance/operator binding is not account-wide fencing;
whole-file rollback at the original path requires an independent watermark and is
unsupported. No restored/copied registration takeover, NFS/power-loss certification,
remote exactly-once claim, broker idempotency, fee/correction/rebate support or
ledger import is added. Full replay/checkpoints grow with history and retain the
existing 16 MB codec cap. Recommend independent B3-D review of normal/interrupted
reducers, journal/response binding, lock ordering, receipt recovery, profile isolation
and copied-state assumptions before any further stage. No B3-D/E implementation,
credentials, Alpaca calls, spending, push, PR or merge occurred in this milestone.

## Phase 3B-B3-B — retain unverified execution evidence, 2026-11-08

Started clean at `7574e3e429fff51fbf9aa7ebeb112fdfd481d4d6` on
`feature/phase3bb3b-fake-execution`. Addressed the confirmed Medium observation
retention finding without changing the previously audited dispatch-lock/handoff
chronology implementation, fake transport, core/ledger or historical admission.

An independent stdin reproduction before editing confirmed that UNVERIFIED
filled=2/notional=198/fee=.10 followed by SHARED accepted=0/notional=0/fee=0
became BROKER_CONFIRMED, permitted explicit rearming, and sent a second order.
Four new regression cases failed before the correction: the original sequence,
pending_replace, replaced and unknown-status quarantine loss.

`_Entry` now retains a tuple of all consistent typed observations, including their
original UNVERIFIED clock labels and timestamps. Event/broker identity binding
occurs before clock-only uncertainty returns. Every new observation respects all
retained cumulative quantity, known notional/fee and shared-clock time constraints.
Latest effective lifecycle rules preserve terminality and pending cancellation.
Exact duplicates remain no-ops; a clock-label/payload change under an existing
event ID is contradictory, not retroactive verification.

Possible fills/terminal activity require a new balance baseline regardless of
clock provenance. Replacement/unknown statuses quarantine regardless of clock.
Per-order hard-fault quarantine prevents later plausible/empty queries from
relabeling the order confirmed or erasing its fault reason. Consistent earlier
evidence remains retained; contradictory inputs do not enter that history.

Recovery remains supported for a lost response or clock-only uncertainty through
a new coherent known-ID shared-clock observation. A zero-fill OPEN order can then
be explicitly rearmed with fresh prerequisites. Compatible increasing fills and
newly known financial fields can be confirmed, but fill/terminal observations
still require the unavailable balance-baseline import before new work. Neither
query nor duplicate observation grants consent, rearms, releases full handed-off
reservations or retries. Protocol/unsupported-state quarantine cannot be cleared
in B3-B. Clocks without a common domain are retained but never treated as aligned.

Independent after-fix reproduction: the original filled-to-zero sequence returns
MALFORMED/POTENTIALLY_SENT, rearm and new preparation are denied, sends remain one,
and cash 200 plus fee 1 stay reserved. Pending replacement stays UNSUPPORTED and
uncertain after an ordinary query, with the same retained reservations.

Added 22 regression cases. Actual focused verification: **166 fake-execution tests
passed, 1 warning**; related paper/core/durable/read-only/reconciliation tests
**590 passed, 1 warning**. Full regression: **1800 passed, 2110 warnings in
70.13 seconds**, preserving all previous 1778 tests. Existing exchange_calendars/
NumPy timedelta deprecations remain unsuppressed. Ruff lint and format passed
(98 Python files), as did diff whitespace, documentation links/fences and scope
checks. Only fake_execution.py, its tests and PAPER_TRADING/PROGRESS changed.

Limits remain arrival-ordered cumulative snapshots without correction, rebate or
stale-query rollback support; in-memory retention is not durable replay/recovery.
No account-wide fencing, real clocks, network transport, credentials, Alpaca API,
SQLite changes, broker execution, B3-C, push, PR or merge.

## Phase 3B-B3-B — targeted fake-execution audit remediation, 2026-11-08

Worked on `feature/phase3bb3b-fake-execution`, starting from clean macOS commit
`f56e3f4b8d504069ab6a77ff4cec4be91c7e38f2`. Main and origin/main remain
`0396a281b094a7f728c63dab93eac4790046a0c2`. Scope is the two confirmed Medium
findings; this milestone does not imply independent reapproval or start B3-C.

- **Unchecked transport-lock wait:** the old final authorization sample preceded
  acquiring the transport lock. Dispatch/refresh now acquire transport before the
  adapter gate; dispatch then acquires authority and rechecks every prerequisite.
  Constructor attachment follows the same transport-before-authority order.
  Stop/revocation/context controls can complete while a sender waits for transport.
  The sent-list append remains the fake linearization point, under all locks;
  `_send()` only re-enters an already owned RLock after final validation.
- **Pre-handoff broker chronology:** each claimed attempt now records `handoff_at`
  from the same admission-clock sample as the request. Initial acknowledgments,
  fills and query observations cannot predate that boundary. Shared simulation
  times are exact UTC/microsecond values; equal boundary times remain valid.
  The typed `FakeClockDomain.UNVERIFIED` explicitly represents unrelated, coarse
  or ambiguous clocks and cannot produce trusted confirmation. Financial/lifecycle
  contradictions remain malformed even when the clock is unverified. All uncertain
  or quarantined attempts retain full reservations, remain stopped and never retry.

Before implementation changes, the three new original-reproduction cases failed:
expiry after a transport wait incorrectly sent once, and both accepted/filled
events preceding handoff were confirmed. After correction all three pass. A
separate stdin reproduction paused a public `requests` reader under its lock:
advancing past consent expiry now returns DENIED/NOT_SENT with zero sends and
releases only the proven unsent shadow reservation. Independent public-interface
early-ack/fill scripts return MALFORMED/POTENTIALLY_SENT, retaining cash 200 and
fee budget 1; repeated dispatch does not send again.

Added **31 regression cases**: transport contention, concurrent control changes,
owner/session/snapshot expiration, query/dispatch lock order, concurrent dispatch,
handoff-first revocation, initial/later chronology, microsecond boundaries,
unverified clocks, contradiction preservation and query resolution without rearm.
Existing test assertions are unchanged; the synthetic harness gains an optional
owner lifetime for deterministic lease-expiry testing.

Actual focused verification: **144 fake-execution tests passed, 1 warning**;
related core/durable/read-only/reconciliation tests **590 passed, 1 warning**.
Final full regression: **1778 passed, 2110 warnings in 69.02 seconds** (all original
1747 plus 31 added cases). Existing exchange_calendars/NumPy timedelta deprecations
remain unsuppressed. Ruff lint and format passed (98 Python files); diff whitespace,
documentation links/fences and the exact six-file change scope were checked.

Limitations remain in-memory-only idempotency and shared-authority ownership,
caller-authored clock alignment, conservative full holds after handoff, no durable
recovery/fencing and no real broker-clock or network support. No credentials,
Alpaca requests, SQLite/core/ledger/strategy changes or historical-admission changes.
No push, PR, merge or B3-C work.

## Phase 3B-B3-B — isolated offline fake execution adapter, 2026-11-08

Started from clean macOS main `0396a281b094a7f728c63dab93eac4790046a0c2`, matching
`origin/main` after a fresh fetch. Created `feature/phase3bb3b-fake-execution`.
Read AGENTS, the approved execution design, existing Mock/core risk and lifecycle,
durable SQLite recovery, read-only adapter and reconciliation boundaries.

**CI evidence limitation:** queried GitHub's connected combined-status and commit
workflow-run tools for that exact main SHA. Both returned empty arrays; the latter
tool filters to PR-triggered runs and cannot establish the push-to-main result.
The local machine has no `gh`. Latest main CI success is therefore **unverified**,
not assumed green. Verify the actual main Actions run before PR integration.
No GitHub credentials were inspected, and no tools/services were installed.

Added three isolated modules, without public package exports or production wiring:

- `fake_models.py`: immutable synthetic session, preparation, operator consent,
  opaque permit, cumulative observation, reservation and typed outcome records.
  Explicit NOT_SENT/POTENTIALLY_SENT/BROKER_CONFIRMED and lifecycle projections.
- `fake_transport.py`: exact concrete scripted emitter/query store with bounded
  deterministic pause barriers. No URL, HTTP method, credential or live-mode input;
  no network client. Accept/reject, timeouts before/after simulated acceptance,
  interruption and arbitrary malformed-object responses are authored offline.
- `fake_execution.py`: identity-owned single-use permit registry, stable synthetic
  IDs/keys, simulated account ownership, final dispatch gate, priority Kill Switch,
  cumulative event validation, safe fixed diagnostics and conservative reservations.

Risk and reservation calculations reuse a private `OfflinePaperCore(MockBroker())`
instead of copying financial logic. Shadow acceptance reserves an intent only;
the separate fake handoff determines transmission. Context/session/policy/consent,
owner expiry and account/quote age are checked after setup **and after all authority
locks are acquired**. An adversarial test first failed when the old clock sample
was reused across authority-lock waiting; moving the final sampling/check inside
that lock made it pass. Stop requests cannot be erased by concurrent rearming.
Same-key preparation reserves once; duplicate dispatch returns its existing result
or rejects an in-progress duplicate. Uncertain attempts are never resent.

All handed-off orders retain full original cash/share/fee reservations, including
terminal responses, until a compatible balance/fee reconciliation implementation
exists. Partial/terminal activity blocks new work; no funds are silently released
or imported into a ledger. Only a proven pre-handoff denial releases that unsent
shadow reservation. Missing cumulative notional/fees remain unknown; known values,
limits, quantities, times and event/broker IDs are checked without booking fills.
Pending cancellation remains nonterminal, replacement/unknown states fence the
instance, and conflicting late terminal events are quarantined. Explicit fake
query recovery of a lost acknowledgment leaves Kill Switch ON.

Ownership is provable only among cooperating instances sharing one in-memory
authority. Conflicting registrations fence both owners; token forgery, stale copies,
reattachment and copy/restore/multi-host modes are rejected. Independent authority
objects, process restarts, database copies and account-wide fencing remain outside
the guarantee. There is no durable attempt/journal, schema/migration, recovery or
real broker adapter. The diagnostic JSON is not a replayable durable audit trail.

Actual verification:

- **113 new adversarial cases**, with network/HTTPS, credential-loader and SQLite
  traps. Tests cover expiry/revocation/kill pauses, both handoff/stop interleavings,
  queued stop/rearm, authority-lock aging, concurrent keys/capacity, forged/cross-order
  permits, unknown ownership, lost responses, malformed/duplicate IDs/events,
  partial/cancel/late/expired states, exact Decimal arithmetic and safe diagnostics.
- Combined fake/core/durable/read-only/reconciliation tests: **703 passed, 1 warning
  in 4.87 seconds**.
- Full offline suite: **1747 passed, 2110 warnings in 70.34 seconds**, preserving
  the original 1634 tests unchanged. Existing exchange_calendars/NumPy generic
  timedelta deprecations remain unsuppressed.
- Ruff lint and format passed (**98 Python files**). Documentation local links,
  fences/table structure, changed-file scope and `git diff --check` were checked.

Only the three new modules, new `test_fake_execution.py` and PAPER_TRADING/PROGRESS
documentation changed. No dependencies, previous tests, financial/core/storage,
GET-only adapter, reconciliation, Kill Switch implementation or historical gate
changes. No `.env`/credential access, Alpaca request, broker order, spending, push,
PR or merge. B3-C has not started. Recommend Astra review of exact handoff and
authority/stop lock ordering, permit reuse, conservative reservation behavior,
synthetic lifecycle evidence and isolation before authorizing further integration.

## Phase 3B-B3-A — architecture audit remediation, 2026-11-08

Design-only remediation on `feature/phase3bb3a-execution-design`, starting clean
at `65b066dc5333c9cb2a601993a4b3abe2e70d1d23`. The independent Astra architecture
review returned CONDITIONAL PASS with two Medium design gaps and one Low lifecycle
mapping gap. This milestone revises only the three authorized documentation files;
it does not implement, test or authorize broker execution.

- **Dispatch boundary:** DISPATCH_COMMITTED now claims one durable attempt but
  does not exempt it from a last-chance account/intent/policy/ownership/session/
  expiry/deadline/Kill Switch check. Consent has a unique ID and order/key binding.
  Define local linearization at the trusted transport's first potentially emitting
  operation, under the same gate as revocation and switch activation. Separate
  NOT_SENT, POTENTIALLY_SENT and confirmed outcomes. Proven pre-handoff aborts need
  a committed ABORTED_NOT_SENT record before reservation release; crashes without
  that proof stay uncertain. No claim of a zero-width clock/network race, timely
  remote receipt, successful rollback after handoff or blind retry.
- **Account ownership:** distinguish the single-database lease from account-wide
  fencing. Specify account/backend/database/path/process/policy-epoch registration,
  restart re-registration, expiry/revocation and no automatic takeover. Future
  operation is restricted to reviewed manual single-instance assumptions until
  stronger ownership enforcement is validated. Copies, restored/rolled-back or
  ambiguous registrations stay fenced. Unknown copies cannot be detected by a
  file lock; reliable fencing needs independent non-rollback authority and an
  actual egress/credential enforcement point that stale workers cannot bypass.
  An independently retained journal watermark is required to detect rollback
  within one epoch; session/registration update gaps fence dispatch rather than
  pretending the two stores commit atomically.
- **Lifecycle:** add an explicit external projection table for new/accepted,
  partial/filled, pending_cancel, canceled, expired, rejected, replacement and
  unknown states. Preserve expiry and replacement semantics instead of guessing
  a Mock state. Specify terminality, admission, reservation and evidence rules;
  stale DAY expiry and cancel requests never justify release. Late/conflicting
  events quarantine readiness; duplicate cumulative updates never become fills.

The design failure matrix covers the eight requested audit scenarios plus
same-account competing processes and post-admission timing uncertainty. Each row
states the expected outcome, submission fence, reservation policy and recovery
evidence. Deterministic clocks/pause barriers and both stop/handoff interleavings
are future B3-B/C acceptance requirements, not implemented concurrency tests.
B3-E also requires independent review of the actual runtime transport; a fake-only
audit cannot approve newly added network behavior.

Actual lightweight validation: `tests/test_paper.py` and
`tests/test_reconciliation.py` passed **251 tests, 1 existing dependency warning,
in 0.65 seconds**, using offline uv/no-sync and current source. Ruff lint and format
checks passed (**94 Python files**). Documentation UTF-8, code fences, local links
and table structure were checked, as was `git diff --check`. No full regression or
new runtime tests were needed for these documentation changes; these checks do
not prove that the proposed dispatch/ownership mechanisms are implemented.

Source/tests, credentials, SQLite, financial ledger, Kill Switch, reservations,
historical admission and endpoint implementations have no changes. No credentials
or broker API calls, spending, push, PR or merge. Independent focused Astra review
of these three revised contracts is recommended before B3-B implementation.

## Phase 3B-B3-A — controlled Paper execution architecture, 2026-11-08

Design-only / offline-only milestone on `feature/phase3bb3a-execution-design`.
Started from a clean macOS main at `781175b596a0e729fcc91b3b5858d55914b1fc14`,
matching `origin/main` after `git fetch origin main`. That commit merges Phase
3B-B2 PR #13. Read the existing core, risk/lifecycle contracts, durable journal/
recovery, read-only adapter, reconciliation models and current paper documentation.

Added `docs/PAPER_EXECUTION_DESIGN.md` and linked it from `PAPER_TRADING.md`.
The design specifies proposed typed evidence/authority, private single-use permits,
explicit one-attempt operator consent, separate observation/submit/cancel scopes,
fixed Paper transport isolation and fail-closed final dispatch checks. Existing
MATCHED reports and identity files never grant execution authority. All names and
types in the design are future contracts; no runtime API or authorization exists.

Preparation commits intent, keys, client ID, reservation and audit together. A
separate dispatch transaction precedes the network boundary; subsequent result/
fill persistence is another transaction. The crash matrix retains uncertain
reservations, prohibits automatic resubmission and requires bounded lookup by the
same client ID. Missing/404/query exhaustion never proves nonacceptance. Restart
always stays killed and invalidates consent; Mock schema-v1 replay stays offline.
A distinct versioned external backend/schema needs later review before integration.

The risk specification requires explicit monetary/freshness/session policies,
fresh quotes and account restrictions, complete current open-order inventory,
conservative post-fee exposures and justified buying-power/reservation overlap.
It grants no numeric spending/order budget. Kill Switch semantics distinguish
blocked new dispatch from in-flight attempts and separately authorized cancellation;
neither a switch change nor a cancellation request proves remote orders stopped.
Current observation gaps in execution prices/fees, broker event sequencing and
non-atomic snapshots remain explicit implementation blockers.

B3-B/C/D/E gates respectively require fake-only adapter evidence, durable crash/
concurrency integration, independent Astra adversarial review, then separate exact
first-order user authorization and runtime readiness evidence. No later stage is
started or authorized. Official Alpaca documentation was consulted on 2026-11-08
through documentation URLs only; no authenticated or broker API request occurred.
The sources support protocol design, not runtime correctness or account identity.

Actual verification:

- Offline targeted regression of paper core, durable recovery, read-only adapter,
  reconciliation, Phase 2C audit and admission tests: **753 passed, 656 warnings
  in 26.29 seconds**. Warnings are existing exchange_calendars/NumPy deprecations.
- `uv run --offline --no-sync ruff check .` and `ruff format --check .` passed;
  **94 Python files** already formatted. `git diff --check` passed.
- UTF-8 readability, balanced code fences and local documentation links checked.
  No runtime contract tests were added because this milestone implements no
  executable contract. Full 1,634-test regression was not rerun for documentation
  changes; the previous full result is recorded in the preceding milestone.

Only three documentation files changed. Source, tests, dependency locks, SQLite,
ledger, reservations, Kill Switch, historical admission and GET-only endpoints
remain unchanged. No `.env`/credential access, broker calls, spending, push, PR or
merge. Recommend independent Astra design review of authority forgery/revocation,
dispatch/kill races, uncertain outcomes, copied-state ownership and financial
reservation/observation semantics before authorizing B3-B implementation.

## Phase 3B-B2 — truncated-history financial lower bounds

Started from clean audited `edf2352465ba3cbcb03af948e96c43c805784f31` on the
existing `feature/phase3bb2-reconciliation` branch. The final scoped independent
audit confirmed the original four cases fixed, but reproduced one remaining
Medium issue: known earlier execution amounts/fees could contradict a later
snapshot while being classified merely as incomplete history. Both independent
cases and two new repository regressions failed before the production change.

The comparison now checks mathematical lower bounds before incomplete-history
classification. Only distinct typed Mock fill events whose cumulative quantity
does not exceed the snapshot's filled quantity contribute. An uninterrupted
predecessor establishes the exact execution delta; a suffix/gap establishes at
least one whole share at the given execution price. Other shares contribute only
the existing minimum positive price tick to the bound. This does not reconstruct
missing executions or hold a historical price constant. Known incremental fees
are summed independently of unknown execution deltas. Greater-quantity future
events are excluded from the earlier snapshot's bounds. The existing isolated
Decimal context is reused, without rounding the aggregate to hide differences.

Both original cases now return ERROR with no surviving MATCHED findings: a known
100 gross execution cannot produce a four-share total of 99; a known .50 charge
cannot become a .25 total. Supported valid incomplete histories stay unknown;
passing a bound never certifies exact history. The bound concerns unsigned
per-order gross execution notional on either side, not cash/net proceeds. The
existing Mock contract explicitly has whole shares, six-decimal positive prices,
nonnegative incremental fees and no corrections/rebates. Missing mandatory typed
details and unsupported corrections are never defaulted or silently accepted;
remote fees and replacement lineage remain unverified. Caller-authored zero Mock
fees do not prove an upstream provider supplied fee evidence.

Verification adds **25 tests**, preserving all existing test bytes. Reconciliation
tests: **154 passed**. Relevant reconciliation/core/durable/read-only adapter
tests: **590 passed, 1 existing dependency warning**. The original independent
audit scripts: **34 passed**, including all six historical/lower-bound cases and
192 legitimate history-subset/snapshot combinations without false ERROR. New
negative tests cover price changes, suffixes/gaps, cancellation, duplicate fills,
future unconsumed events, unknown fees, unsupported corrections/rebates, BUY/SELL
gross semantics and exact minimum-tick boundaries under precision/trap changes.
Full offline regression: **1634 passed, 2110 warnings in 61.17 seconds**,
preserving all original 1609 tests. Warnings remain the existing unsuppressed
exchange_calendars/NumPy deprecations. Ruff lint and format checks passed for
**93 files**, as did `git diff --check`.

Production changes are confined to `reconciliation.py`; appended tests and paper/
progress documentation are the other changes. No contracts/models, SQLite/core,
broker adapter, ledger, strategy, historical admission gate or dependency changed.
No credentials, authenticated requests, automatic imports, Kill Switch changes,
push, PR or merge. An independent targeted review is recommended before approval.

## Phase 3B-B2 — local event evidence audit remediation

Started from audited `3d4ac5e6afb69eb31c4b277e1bba4abddbc08240` on
`feature/phase3bb2-reconciliation`, with a clean macOS working tree. The scoped
independent audit reported one Medium finding: malformed local histories could
leave lifecycle/quantity/average fields MATCHED even though the overall report
remained INDETERMINATE. Added the four original regressions before changing the
implementation; all four failed on the audited code.

Reconciliation now validates all supplied history before comparing any facts:

- Reuse Phase 3A `TRANSITIONS`, existing typed `BrokerEvent` semantics and isolated
  80-digit Decimal arithmetic. Check IDs/sequences/order, creation/capture times,
  cumulative quantities, request limits and terminal-state coherence. Reject
  duplicated execution/status events rather than replaying or deduplicating them.
- An uninterrupted per-order execution history from acknowledgement/rejection
  supports exact incremental notional/fee recomputation and snapshot-prefix
  validation. Interleaved known orders are handled without false sequence gaps.
  Cancellation/status updates never count cumulative quantities as new fills.
- Contradictory history yields a fixed ERROR report with no MATCHED findings.
  Missing histories, gaps, legacy suffixes and truncated tails explicitly yield
  unknown `local_history`; mandatory typed fields are never silently defaulted.
  Snapshot equality still describes supplied values only. Valid unconsumed events
  are unknown and suppress affected lifecycle/average matches without importing
  them or resubmitting uncertain orders. Remote fees/replacement lineage stay
  unsupported, even when local history agrees.

All four original cases now return ERROR: `0 -> 3 -> 2`, cancellation followed by
a partial fill, events before order creation, and `2 * 99 = 198` versus a claimed
`201.010`. Additional independent hand checks confirm `99.123456 + 98.654321 =
197.777777`, fees `.01 + .02 = .03`, no extra amount on cancellation, and detection
of a one-microdollar aggregate discrepancy under a low-precision caller context.

Final verification: **47 added tests**, preserving the original reconciliation
test bytes and all original 1562 tests. Combined reconciliation, paper core,
durable recovery and read-only adapter tests: **565 passed, 1 dependency warning**.
Full offline regression: **1609 passed, 2110 warnings in 61.25 seconds**. Existing
exchange_calendars/NumPy deprecations remain unsuppressed. Ruff lint passed and
format checks passed for **93 files**. `git diff --check` passed.

The two comparison modules, appended reconciliation tests and paper/progress docs
are the only changed files. Real durable partial-fill histories, including after
restart, reconcile without changing SQLite file hashes, core state, pending
reservations, broker call counts or Kill Switch. No prior source implementation,
SQLite schema, dependencies, ledger/strategy, historical admission gate, broker
adapter or credentials changed. No authenticated requests, push, PR or merge.
These are caller-supplied Mock history consistency checks, not authenticated
broker history, an atomic portfolio reconciliation or trading authorization.
Independent review of the targeted remediation is recommended before PR approval.

## Phase 3B-B2 — offline read-only broker reconciliation

Started from clean main `a7145875ba7ca52b8b8ad05704ba6a953845fc61`, matching
both local `origin/main` and a fresh `git ls-remote origin refs/heads/main` check.
PR #12 is confirmed merged through GitHub. Created
`feature/phase3bb2-reconciliation` from that baseline.

**Preparation limitation:** main Actions success could not be independently
confirmed: the local machine has no `gh`, the connected combined-status endpoint
returned no legacy statuses, and the workflow-run connector filters to PR events
and returned no runs for the main merge. This is not evidence of either success
or failure. The intended main workflow remains configured; verify its actual run
before a future PR. No CI configuration was changed or tools installed.

Implementation is a separate comparison layer:

- Frozen local/remote evidence, explicit local/client/broker ID bindings, query and
  pagination assertions, fixed failure/finding codes, freshness policy and scoped
  immutable reports. No mapping is inferred from Mock IDs or idempotency strings.
- Deterministic injected evaluation time, exact rational cumulative-fill price
  checks and local/remote/policy fingerprints. No dependency on caller Decimal
  rounding; report JSON excludes raw private identifiers and financial values.
- MATCHED describes specific scoped input facts; aggregate precedence is ERROR,
  MISMATCH, INDETERMINATE, MATCHED. Missing orders never prove nonexistence.
  Empty queries do not certify orders; evolving reads, replacement lineage gaps,
  balance semantics and unobserved limits/fees remain explicit unknowns.
- Existing account/observation constructors and financial codecs are revalidated.
  Duplicate/malformed records fail closed. Known acquisition errors stay ERROR
  even if stale local state prevents comparison. No source-truth authentication
  or all-time history guarantee is inferred from hashes or pagination assertions.
- `capture_local` reads an already-owned DurablePaperCore memory snapshot under
  its existing RLock. It never opens/replays SQLite or projects holdings. Normal
  reconciliation consumes data objects only, with no broker/core write methods.
- Default FULL scope does not certify an atomic account. Trading authorization,
  atomicity and account-wide reconciliation flags always remain false, including
  a completely MATCHED identity-only report.

Final verification: 82 new synthetic tests; combined reconciliation, original
paper, durable and read-only adapter tests **518 passed, 1 existing dependency
warning**. A development edge-case regression exposed replacement term/ID changes
being overclassified (3 failing cases before correction); final behavior leaves
them unknown without lineage. Independent hand check: 2 x 100.505 = 201.010,
still consistent at Decimal precision 2 without authorizing trading. Core memory,
SQLite bytes, submission counts, reservations and Kill Switch are unchanged by
capture/reporting, including after offline crash recovery.

Full offline regression on the final code: **1562 passed, 2110 warnings in 61.48
seconds**, preserving all original 1480 tests. Warnings are existing
exchange_calendars/NumPy generic timedelta deprecations, without suppression.
Ruff lint passed, format checks passed for **93 files**, and `git diff --check`
passed. Existing tests, dependencies and all prior implementation files are
unchanged; only the two reconciliation modules, new test file and two docs changed.

No authenticated broker calls, credential reads, new trading endpoints, schema
migrations, accounting/strategy/Phase 2C admission changes, push, PR or merge.
Phase 3B-B3 remains unimplemented and requires separate approval, stronger broker
identity/event/lineage evidence and independent review. Current local state remains
MockBroker simulation; caller-supplied bindings/position compatibility and captured
observations are not cryptographically authenticated. Full financial settlement,
fees, corporate actions, consistent broker snapshot cuts and real reconciliation
remain unsupported rather than silently assumed.

## Phase 3B-B1 — bootstrap cleanup race remediation

Started from audited `b539c2f67e7a5bab226d9ec23c95009d06365674` on
`test/alpaca-paper-readonly-smoke`. Independently reproduced delayed cleanup
deleting a newly published identity in a temporary repository before editing
production code. Added two cross-process regressions first; both failed on the
old implementation (2 failed, 7 deselected).

`identity_directory` now holds the same nonblocking exclusive POSIX `flock` for
all cooperating identity operations. The stable `.identity.lock` is a private,
owner-only, regular 0600 file in the existing ignored 0700 directory. Links,
unsafe metadata and changed named inodes are rejected. The critical section spans
bootstrap preflight/account GET/publication, identity-file reads, or cleanup's
validation through unlink/fsync. Lock contention and system errors fail closed
without retries. Descriptor close or process exit releases the lock; cleanup never
deletes/replaces its pathname. Existing atomic exclusive publication is unchanged.

Actual verification:

- The original independent stale-cleanup sequence now rejects both competing
  operations while cleanup is active; a later explicit publication survives.
- **11 new locking tests** cover real spawned processes, stale cleanup, paused
  publication, four simultaneous publishers, process exit, stable lock inode,
  normal cleanup, unsafe locks, replaced inode and fixed lock-error diagnostics.
- Combined locking/identity/smoke/adapter suite: **375 passed, 1 existing warning**.
- Full offline regression: **1480 passed, 2110 warnings in 68.07 seconds**,
  preserving all prior 1469 tests. Existing exchange_calendars/NumPy deprecations
  remain unsuppressed.
- Ruff lint passed; formatting passed for **90 files**; diff whitespace checks passed.
- Only the identity helper, new locking tests and documentation changed. Account-
  number/UUID matching, adapter, smoke CLI, credential loader, SQLite, financial
  ledger, orders/reservations, Kill Switch, historical admission and dependencies
  remain unchanged. No credentials were accessed and no Alpaca calls were made.

Guarantees require cooperating processes using the same stable path on a trusted
local macOS/Linux filesystem. Do not manually delete the lock while operations
may be active. NFS, root/same-user malicious tampering, ACL security and power-loss
durability remain outside these guarantees. The identity pin remains operator
configuration rather than signed broker evidence. No push, PR or merge is included.

## Phase 3B-B1 — first-use Paper account identity bootstrap

Extended the audited smoke entry point at `d88a5903bbbc06b55a1595d692e721b97c0e32e7`
on `test/alpaca-paper-readonly-smoke`. No actual credential or authenticated
request was accessed during implementation.

- New `readonly_bootstrap` CLI defaults to an offline dry-run. A separate opt-in
  and the literal Paper host are required before a hidden account-number prompt;
  echo fallback fails closed. The input is not a command argument.
- Added a separate immutable `PaperDiscoveryConfig`, accepted by the existing
  transport only for account GET. Normal read configuration still requires its
  expected UUID. Shared HTTP error classification/guarded JSON parsing was factored
  without duplicating the transport or validation rules.
- Exactly one account GET per opted-in bootstrap invocation; only an exact
  operator account-number match and canonical nonzero UUID can produce a pin.
  This establishes operator/response consistency, not independent broker identity,
  trading authorization, reconciliation or full account-data validity.
- Local UUID pin is Git ignored, owner-only (directory 0700/file 0600), atomically
  published with exclusive creation and never overwritten. Unsafe paths, links,
  permissions, duplicate keys and unknown schemas fail closed. No raw response,
  account number or credentials are retained. Explicit offline cleanup is provided.
- Existing smoke CLI can consume this private pin without UUID command arguments;
  every normal expected-account match remains active. Discovery never automatically
  chains into orders, positions or the smoke test.

Actual verification:

- **68 new mock-only identity tests**, combined identity/smoke/adapter checks:
  **364 passed, 1 existing dependency warning**.
- Full offline regression: **1469 passed, 2110 warnings in 63.98 seconds**,
  preserving all previous 1401 tests. Existing exchange_calendars/NumPy timedelta
  deprecations were not suppressed.
- Ruff lint passed; format check passed for **89 files**; diff whitespace checks
  passed. Existing tests were not modified.
- Executed bootstrap default dry-run only: credentials_loaded=false and
  requests_attempted=false. Authenticated transport is mocked in every test.
- SQLite, orders/reservations, Kill Switch, financial ledger, strategies, historical
  execution gates, credentials loader, dependencies and lockfile remain unchanged.

Independent review is recommended before a first authenticated bootstrap. Real
API permissions, actual Dashboard numbering format and runtime data remain
unverified. The local pin is operator-controlled configuration, not signed evidence;
same-user/root tampering, ACLs, hostile filesystems and power-loss durability are
outside the implemented guarantees. Interrupted pending files are not consumed;
broad filesystem failures may require manual cleanup. No push, PR, merge or next
phase is part of this delivery.

## Phase 3B-B1 — manual Paper read-only smoke entry point

Started from clean merged main `99d57209bc2f17e9fcf52c6c8a5e9f0d3a73bf34`,
matching the local `origin/main` reference. Work is isolated on
`test/alpaca-paper-readonly-smoke`.

Added `python -m alphaforge.paper.readonly_smoke`, reusing the existing observation
adapter and its validation/transport unchanged. Default dry-run neither loads
credentials nor constructs a client. Real reads require the full
`--allow-paper-get` flag, exact Paper hostname and an independently supplied valid
expected account UUID before the approved local credential loader is called.
Only account/orders/positions reads are exposed; failures stop subsequent reads.
Output contains fixed summary labels and booleans, including typed errors, schema
validation and order traversal status. It never serializes financial responses,
identifiers or exception messages, and always declares observations unreconciled
and non-atomic. Argument errors also omit private supplied values.

Actual verification:

- New mock-only smoke tests: **37 passed, 1 existing dependency warning**.
- Smoke plus existing adapter tests: **296 passed, 1 existing dependency warning**.
- Full offline regression: **1401 passed, 2110 warnings in 64.40 seconds**,
  preserving all 1364 existing tests. Warnings remain existing
  exchange_calendars/NumPy timedelta deprecations, without suppression.
- Ruff lint passed; format check passed for **86 files**; `git diff --check` passed.
- Executed the default dry-run only: DRY_RUN, credentials_loaded=false,
  requests_attempted=false. No authenticated API invocation occurred.
- Existing adapter/models, SQLite, durable/offline core, reservations, Kill Switch,
  historical admission, ledger, strategies, dependencies and lockfile are unchanged.
- `.env` ignore/tracking status checked without opening its contents. No real
  credentials, account responses or generated evidence were accessed or committed.

Runtime broker compatibility and real authentication remain unverified. Bounded
pagination exhaustion does not certify vendor history completeness, and validated
GETs are not reconciliation or authorization. Any later manual network invocation
requires separate operator authorization and independently confirmed Paper
credentials/account identity. No push, PR, merge or next-phase work is authorized
by this milestone.

## Phase 3B-B1 — targeted read-only audit remediation, 2026-11-07

Started with a clean worktree on `feature/phase3bb1-alpaca-readonly` at audited
commit `1a2299cea3a5ffa0e0aa9c1ca46b04c4f325952d`. Reproduced all three findings
from the independent conditional-pass audit before changing production code.

Corrections remain limited to the observation validators:

- Fill-average parsing now distinguishes zero filled quantity from positive fills.
  Explicit null and zero values are retained for unfilled orders, including the
  reported Decimal exponent. Positive fills still require a finite positive
  average. Missing required fields, unfilled positive averages and invalid
  numeric values remain errors; no value is silently replaced or invented.
- Added an explicit status-to-event-timestamp compatibility matrix. Other
  nonterminal statuses reject terminal timestamps; each terminal state permits
  only its corresponding event time. CALCULATED permits filled_at only when
  fully filled, consistent with its documented filled-or-done-for-day meaning.
  Event timestamp keys remain required but values may be null even for terminal
  states. Populated times must still satisfy exact lifecycle ordering.
- RFC 3339 offset hours 00–23 and minutes 00–59 are checked in the original text
  before datetime normalization. UTC, supported offsets and exact nanoseconds
  retain their existing semantics.

Actual offline verification with Python 3.12.16:

- Before production changes, the original external Astra reproductions returned
  **8 failed**. The new pre-fix subset returned **54 failed, 4 passed** across
  zero-average, contradictory-state and malformed-offset cases.
- After correction, the same unmodified external Astra reproductions returned
  **8 passed**. The adapter suite returned **259 passed, 1 existing dependency
  warning, 0.60 seconds**: all 163 original cases plus 96 new parameterized cases.
  AST comparison confirmed all original tests, fixtures and fake transports are
  unchanged. New cases also cover required versus nullable fields, positive-fill
  prices, terminal/nonterminal combinations, CALCULATED and valid offset ordering.
- `PYTHONPATH=src UV_CACHE_DIR=/private/tmp/alphaforge-phase3bb1-uv
  MPLBACKEND=Agg MPLCONFIGDIR=/private/tmp/alphaforge-phase3bb1-mpl TZ=UTC
  uv run --offline --no-sync python -B -m pytest -q -p no:cacheprovider`:
  **1364 passed, 2110 warnings, 55.92 seconds**. All original 1268 cases pass.
  Warnings remain the existing exchange_calendars/NumPy timedelta deprecations;
  none were suppressed.
- Ruff lint, format (**84 files already formatted**) and diff checks passed.
  Protected code comparison against the audited commit is unchanged: durable
  core, SQLite, Kill Switch, mock broker, ledgers, strategies, historical gates,
  credential guard, transport, pagination, lockfile, dependencies and CI.

Official provider model/lifecycle documentation and RFC 3339 were checked via
public documentation only; references and the supported matrix are in
`docs/PAPER_TRADING.md`. No Alpaca API request, real credential/.env access,
broker authentication test, order, push, PR, merge or Phase 3B-B2 work occurred.
Runtime API behavior remains unverified; observations remain non-atomic and
unreconciled, and custom transports remain explicitly trusted application code.
Independent review of these three repairs is still recommended before PR approval.

## Phase 3B-B1 — Alpaca Paper read-only observations, 2026-11-07

Verified Darwin, a clean main at `48dc7ee0a874ff9b615203115dd23509cd218e14`,
and matching origin/main after fetching. Main contains PR #10, the Phase 3B-A
implementation and its recovery remediation. Created
`feature/phase3bb1-alpaca-readonly` from that baseline.

Added an independent observation layer, not an execution broker:

- `paper/readonly_models.py`: immutable account/order/position observations,
  exact Decimal and nanosecond-time validation, explicit offline/runtime config,
  typed fixed errors, closed endpoint/request and query contracts.
- `paper/alpaca_readonly.py`: only GET account/orders/positions at the fixed
  `https://paper-api.alpaca.markets` origin; verified default TLS, separate
  connect/read timeouts, no redirects/proxies/retries, bounded responses/pages.
  No implicit credential discovery; reuse only the existing credential validator
  and raw-response security guard. No `.env` values were read.
- Order-ID cursor pagination preserves tied submission times. Exclusive date
  bounds are applied locally, since the documented ID cursors cannot be combined
  with API date filters. Short-page exhaustion, duplicate/order/filter checks
  and partial-page failures are explicit. Query status defaults to ALL.
- Collections use account-identity checks before and after traversal, retain
  identity/page hashes and UTC acquisition intervals, and always remain
  non-atomic and unreconciled. No order/account import into SQLite, Kill Switch
  changes or historical execution authorization is provided.
- Expanded `docs/PAPER_TRADING.md` with configuration, endpoint/error/privacy
  contracts, supported subsets, pagination and Phase 3B-B2 entry criteria.

Verification on Python 3.12.16 with the existing locked environment:

- New focused suite: **163 passed, 1 existing dependency warning, 0.42 seconds**.
  Every test disables real socket connections. Cases cover methods/paths/hosts,
  redirects, TLS/timeouts/truncation, malformed JSON/Unicode, raw/escaped/nested
  synthetic credential echoes, numeric/time boundaries, identities/restrictions,
  pagination and the existing concrete-MockBroker execution boundary.
- `PYTHONPATH=src UV_CACHE_DIR=/private/tmp/alphaforge-phase3bb1-uv
  MPLBACKEND=Agg MPLCONFIGDIR=/private/tmp/alphaforge-phase3bb1-mpl TZ=UTC
  uv run --offline --no-sync python -B -m pytest -q -p no:cacheprovider`:
  **1268 passed, 2110 warnings, 56.93 seconds**. All original 1105 cases pass
  unchanged. Warnings remain the existing exchange_calendars/NumPy generic
  timedelta deprecations; none were suppressed. PYTHONPATH explicitly selects
  current repository source; uv used the installed locked dependencies without
  network or environment synchronization.
- Ruff lint and format checks passed, **84 Python files already formatted**;
  `git diff --check` passed. No dependency, lockfile or CI configuration changes.
- Existing core, durable recovery/storage/codec, broker, financial ledgers,
  strategies, Phase 2C/2D verification/admission and original tests are unchanged.
  `.env` remains ignored and untracked; no values were opened or printed.

Public official API documentation was consulted on 2026-11-08 UTC. **No Alpaca API
request (authenticated or unauthenticated) was made**, and no real credential,
account or response was inspected. No new CI secrets, paid dependencies, spending,
remote push, PR or merge. Runtime schema/access/pagination remain unverified.

Limitations: small long-only USD observation subset for the five initial symbols;
no short/margin-negative/complex/notional-only support. Socket inactivity limits
are not an overall request deadline. Mutable broker data cannot be reconciled by
these non-atomic GETs. Hashes establish byte identity only. Returned private fields
must be protected by callers. Independent Astra review is recommended for endpoint
isolation, credential echoes, ID pagination, numerical/timestamp boundaries and
execution separation before PR approval. Phase 3B-B2 has not begun.

## Phase 3B-A — targeted recovery audit remediation, 2026-11-07

On `feature/phase3ba-durable-paper`, verified a clean worktree at audited commit
`582d9a2a9ce26bfba3aced343c9b0bd34fec760f` and read the independent conditional-pass
finding. The Medium defect was recovery treating every historical STALE_STATE as
a permanent fault, although submit also records that code for ordinary stale
account/quote risk rejections. No Critical/High finding was reported by that audit.

Added the typed FaultKind classification derived from validated AuditEntry
provenance. Only the exact risk-rejection shape is recoverable: matching REJECTED
order/reason/creation timestamp, no acknowledgment/fill/fees or unrelated context.
Clock, protocol, recorded storage and ambiguous provenance remain hard. New
recovery explicitly fences a hard marker even if a legacy halt flag was false.
No diagnostic message matching or caller-provided safe labels are used. Account,
reservation, idempotency, unresolved-transport and Kill Switch checks still apply.

Preserved SQLite schema v1 and serialized AuditEntry fields. Historical RECOVERY
records without a policy tag replay using RecoveryPolicy.LEGACY_V1, reproducing
the old snapshots exactly. After validating history, current recovery uses the
classified rule and appends RecoveryPolicy.CLASSIFIED_V1. Unknown/malformed tags
fail closed. Existing raw payloads, header/prefix hashes and chain entries are not
rewritten; no migration or downgrade support is claimed. Added a 13,811-byte pure
synthetic golden RECOVERY fixture captured from the audited implementation before
editing it, including its header/prefix/record hashes. Tests reconstruct the same
prefix and prove byte preservation across repeated mixed-policy reopens.

Actual verification:

- Before changing implementation, the two new independent-scenario regressions
  (stale account and stale quotes) both failed: the order was acknowledged once but
  recovery_required remained true. Both now pass, retaining the same ID/key and
  exact $600 + $3 reservation, requiring fresh account input and explicit enabling
  before a new order can be accepted. Reopening again preserves the result.
- Added 18 cases total, covering the two positive scenarios, the frozen legacy
  record, ambiguous provenance, typed hard faults, a persisted regressing-clock
  fault, a real out-of-order event after a stale rejection, an unresolved PREPARED
  prefix, corrupt checkpoint and unknown recovery policy. Existing storage locks,
  four-stage transaction rollback, crashes, partial fills and Kill Switch tests
  remain unchanged/passing. Missing broker evidence stays unresolved and is never
  automatically resubmitted, including after repeated reopening.
- Focused paper run: `PYTHONPATH=src .venv/bin/python -B -m pytest -q
  -p no:cacheprovider tests/test_durable_paper.py tests/test_paper.py --tb=short`:
  **177 passed, 1 warning, 3.74 seconds**. The original external audit's two
  known-acceptance control/reproduction cases also passed: **2 passed, 1 warning,
  0.29 seconds**. Temporary audit scripts were not copied into the repository.
- Full offline package rebuild/regression with committed uv.lock, Agg/UTC and the
  existing writable temporary Matplotlib cache:
  `UV_NO_EDITABLE=1 uv run --offline --locked --reinstall-package alphaforge
  python -m pytest -q`: **1105 passed, 2110 warnings, 57.69 seconds**. All 1087
  prior tests pass. Warnings remain existing exchange_calendars/NumPy generic
  timedelta deprecations; no suppression was added.
- Ruff lint/format and diff whitespace checks passed. No changes to the original
  Phase 3A core, MockBroker, storage transactions/schema, financial ledgers,
  historical admission/verification, strategies, dependencies or lockfile. No
  credential access, network trading, external broker integration or paid service.

Remaining limitations are the existing local SQLite/filesystem assumptions,
caller-attested financial snapshots and lack of external broker reconciliation.
This targeted verification is not a new independent approval. Recommend focused
Astra verification of fault provenance, legacy/mixed-policy replay, hard-fault
fences and unresolved-order reservations before PR preparation. No push, PR,
merge or next phase is authorized by this milestone.

## Phase 3B-A — durable offline paper sessions, 2026-11-07

The user explicitly authorized this offline persistence phase. Verified Darwin,
clean Phase 3A feature worktree and fetched origin/main at
`8aa2a96fc20cca42e9e1ef3c8a17773811c896f1` (merged PR #9), containing
`0b10610fb771f5d6bbdd37b165e287a3b393c6b1`. Created
`feature/phase3ba-durable-paper` from that merged baseline. The older local main
reference was left unchanged; implementation is based on the fetched merge.
No credential file/API-key read, external trading API or paid service was used.

Added the separate DurablePaperCore facade, a standard-library SQLite store and a
closed typed JSON codec. The existing OfflinePaperCore remains memory-only and
retains its state/risk/ledger behavior. Its only control-flow extension is a no-op
pre-transport checkpoint hook. Added exact remaining cash/share/fee reservation
properties to existing order records; no second risk engine or financial ledger.

Schema v1 uses a fixed SQLite application ID and header, journal, checkpoint and
orders tables. Journal/checkpoint/unique keys/order reservations/audit state commit
together under BEGIN IMMEDIATE. START, pre-transport PREPARED, independent BROKER
acceptance, and DONE are separate commits: there is no distributed atomic
transaction between the core and MockBroker. The store requires DELETE journaling,
synchronous FULL, a stable local file and a lifetime advisory single-owner lease.
Database files/journals/leases are ignored by Git; no new dependencies were added.

Open validates schema, SQLite integrity, typed canonical JSON, journal sequence,
SHA-256 chain, full replay checkpoints and the order/reservation projection. It
reconstructs recorded history through the existing core on a new private memory
mock, then consumes only already committed mock events. Replaying captured mock
commands is state reconstruction, not a new durable submission. A missing broker
record is never retried. Stable IDs, keys, partial quantities, fees and reservations
survive reopening; incomplete submissions/cancellations remain unresolved with
their reservations. Confirmed captured acknowledgments can reconcile an uncertain
response. Protocol/clock faults retain their fence. Every successful reopen
persists Kill Switch ON, invalidates the old account and requires a newer explicit
account snapshot before rearming. Recovery-write failure returns no usable owner.

Actual verification and fault evidence:

- Two targeted implementation regressions failed before correction. An interrupted
  cancellation without a BROKER record could wrongly clear recovery_required because
  its original order was already acknowledged. A persisted unresolved-transport flag
  now distinguishes submit acknowledgment from cancellation resolution. Separately,
  a forged/rehashed PREPARED mismatch could be swallowed by the core's generic
  transport-failure handler and treated as uncertainty. Sticky replay-validation
  failure now rejects the file even if that handler catches the exception.
- Final focused run: `PYTHONPATH=src .venv/bin/python -B -m pytest -q
  -p no:cacheprovider tests/test_durable_paper.py tests/test_paper.py`:
  **159 passed, 1 warning, 3.69 seconds** (62 new tests plus all 97 Phase 3A tests).
  Tests use synthetic accounts/prices and real child-process os._exit at START,
  PREPARED, BROKER and DONE, cancellation and partial-fill restart boundaries,
  repeated reopens, duplicate/out-of-order events, concurrent keys/cash competition,
  active Kill Switch races, cross-process ownership, SQLite locking, mid-transaction
  rollback, filesystem substitution, corrupt/rehash evidence, incompatible schema,
  recovery publication failures, exception redaction and unchanged historical denial.
- Full offline rebuild and regression:
  `UV_NO_EDITABLE=1 MPLBACKEND=Agg MPLCONFIGDIR=/private/tmp/alphaforge-phase3ba-mpl
  TZ=UTC uv run --offline --locked --reinstall-package alphaforge python -m pytest -q`:
  **1087 passed, 2110 warnings, 64.91 seconds**. All original 1025 tests are
  unchanged/passing. Warnings remain existing exchange_calendars/NumPy generic
  timedelta deprecations, without suppression. uv required permission for its
  existing local cache lock; dependency/build work was offline with the committed lock.
- Ruff lint and format checks passed. Local Python is 3.12.16 and SQLite 3.53.1.
  Existing backtesting, accounting, historical admission/verification, strategies,
  ingestion, original tests, configs, workflow, dependencies and uv.lock are unchanged.
  Static review and runtime denied-network/credential-loader tests confirm the new
  facade has no external broker/network/credential dependency.

Remaining limits are explicit: one local macOS/Linux owner per stable DB path,
trusted filesystem and storage flush/locking assumptions; no physical-power-loss,
faulty-disk, NFS, hostile filesystem or global uniqueness guarantee. Full snapshots
and replay favor small experiments, not throughput/compaction. No schema migration,
automated backup, manual unresolved-order override, external broker reconciliation
or authenticated account balances. Snapshot economics remain caller-owned, and
hashes authenticate neither market truth nor an adversarially rewritten history.
No real historical execution admission, financial ledger/strategy changes, broker
adapter or next development phase is enabled. Ubuntu CI has not run on this local
branch. Recommend independent Astra review of transaction/crash boundaries,
unresolved cancel handling, replay-validation failures, reservation reconstruction,
lease/locking/storage faults and restart rearming before PR preparation.

## Phase 3A — offline paper order core, 2026-11-07

The user explicitly authorized this offline phase. Verified Darwin, clean main and
freshly fetched origin/main at `d08b534b6a916fa2b052f45b9eff807316cb85ed`.
GitHub CI run 42429387592 on that exact main commit completed successfully; all
`Tests and Ruff` job steps succeeded. Created `feature/phase3a-paper-core` from
main after reading AGENTS, the engine, ledger, contracts, risk controls and tests.
No .env/API-key read, trading endpoint, real order or paid service was used.

Added `alphaforge.paper` with frozen typed contracts, a Broker protocol, concrete
deterministic MockBroker and OfflinePaperCore. Reused existing Side/OrderRequest,
whole-share and financial validation, isolated Decimal arithmetic and the existing
Portfolio snapshot/accounting path. No new settlement/P&L ledger or backtest-engine
rewrite. Paper fills record cumulative quantity/notional and incremental fees;
they invalidate account input rather than inventing post-fill balances.

Implemented guarantees within one process:

- Explicit CREATED/SUBMITTED/PARTIALLY_FILLED/FILLED/CANCELED/REJECTED transitions,
  deterministic session-scoped order IDs and client idempotency keys. Replays return
  the latest record; conflicting key reuse rejects. Keys/reservations precede the
  broker call. Process locks serialize concurrent submissions and mock journal writes.
- Whole-share limit orders only, explicit fee budgets and no implicit starting cash,
  buying power, positions or marks. Absolute USD order/position/gross caps include
  existing holdings, pending buys, unspent fees and adverse limit premiums. No margin,
  pending-sale funding or exposure credit. Selling may reduce passive cap breaches;
  reserved shares prevent overselling. Financial inputs reject lossy rounding,
  nonfinite/negative values and unsupported precision rather than repairing them.
- Explicit fresh account revisions and UTC quotes, with age/sequence/clock checks.
  Unknown or stale state, unconsumed events and any fill awaiting account reconciliation
  block new acceptance. Normalized events bind to the mock journal, strict sequence,
  identity, state, quantities, limit terms and fee budgets; exact replays do not refill.
- Startup Kill Switch is on. It rejects new submissions without claiming cancellation
  of existing orders. Existing fills still process; explicit mock cancellation is
  separate. Unknown transport outcomes/protocol/clock faults halt and retain identities.
  Terminal outcomes cannot reopen. Fixed diagnostics never echo generic exception text.
- Ordered in-memory audit records configuration, account snapshots, intent, state,
  broker event and exact amounts. Clock failure records null, not an invented time.
  No file publication, credential handling, network transport or live fallback exists.

Recovery is deliberately limited: no database, durable journal, restore/reconcile
API, cross-process idempotency or crash-safety claim. Reattachment to an existing
mock is refused; new objects start killed/uninitialized. Explicit NEW offline
sessions can reuse old keys because memory does not survive restart. A supplied
account snapshot is an offline caller's consistency attestation, not authenticated
broker truth. Documentation distinguishes those assumptions from implemented checks
and lists separate approval/review criteria for any future Alpaca Paper adapter.

Actual verification:

- Initial focused tests: 92 passed. Final boundary review added four interrupt
  cases (submission/cancel x KeyboardInterrupt/SystemExit): **4 failed before
  correction**, proving a caller could catch an interrupt without the stop being
  engaged. Transport handling now fences first and then propagates the interrupt;
  unacknowledged pending orders also block new requests. Abrupt process death
  remains outside the in-memory guarantee.
- One additional event-commit interrupt regression failed before correction. The
  event sequence could advance before account invalidation. Fill snapshots now
  invalidate before any commit/sequence advance, and interrupted state/audit commits
  fence the core before propagating the exception. No old snapshot is spendable.
- Final `PYTHONPATH=src .venv/bin/python -B -m pytest -q -p no:cacheprovider
  tests/test_paper.py`: **97 passed, 1 warning, 0.50 seconds**. Coverage includes
  partial fills, all terminal paths, key/event replays, concurrent requests,
  multi-asset reservations/caps, stale/unknown accounts, invalid numbers, clock
  faults, lost responses, restart limits and unchanged historical rejection.
- Independent authored fill sequence: 1 @ 99 + fee .25; 2 @ 100 + fee .50;
  1 @ 98 + fee .25. Hand expectations: notional 397, fees 1, cash 1602, quantity 4,
  basis 398, realized P&L 0, unrealized P&L 2 and equity 2002 at mark 100. Existing
  Portfolio and paper event totals matched. The executable documentation example
  passed with one partial fill and explicit mock cancel, leaving its seed ledger
  untouched until explicit reconciliation.
- Final `UV_NO_EDITABLE=1 uv run --offline --locked --reinstall-package alphaforge
  python -m pytest -q`, with Agg/UTC and writable temporary Matplotlib cache:
  **1025 passed, 2,110 warnings, 54.60 seconds**. All original 928 tests are
  unchanged/passing. Warnings remain existing exchange_calendars/NumPy generic
  timedelta deprecations; none were suppressed. The installed package was rebuilt
  offline with existing dependencies; all 43 installed Python files match source.
- Ruff lint/format passed (77 formatted Python/Markdown files); diff whitespace
  checks passed. Static import/endpoint review found no network, credential,
  subprocess or filesystem transport in the new package. Tests denied file-open,
  socket-connect and credential-loader calls while exercising the offline core.
- Existing backtesting/accounting, historical contracts/admission, verification,
  strategies, ingestion, configs, original tests, workflow, dependencies and uv.lock
  are byte-identical to main. Only the paper package, new tests, PAPER_TRADING.md
  and this milestone record change. No generated data or temporary scripts included.

Remaining limitations: no external broker integration, market matching/liquidity,
market orders/TIF/expiry, corporate-action/settlement/withholding model, authenticated
account truth or durable recovery. New Phase 3A code has local macOS verification;
its Ubuntu CI has not been run because this branch was not pushed. Baseline main's
green CI is not approval of the new code. Recommend independent Astra review of
concurrent keys, reservations/fee boundaries, event replay/ordering, lost acknowledgments,
interrupts/cancel races, stale snapshots, process-loss limitations and historical
barrier isolation before any PR. No independent approval, push, PR, merge or Phase
3B implementation is implied or performed.

Baseline CI: https://github.com/liltonyli/AlphaForge/actions/runs/42429387592
See `docs/PAPER_TRADING.md` for public interfaces, assumptions and Phase 3B criteria.

## November sprint — GitHub Actions CI preparation, 2026-11-07

Verified Darwin and a clean main at `13d30c28a75b5cec36045b62d74007cb9e33a614`,
identical to freshly fetched origin/main. GitHub confirms PR #7 is merged at that
commit and includes the Phase 2D-D implementation and audited remediation. Read
AGENTS, pyproject.toml, uv.lock, .python-version and existing test configuration;
created `infra/github-actions-ci` from main without modifying main.

Added `.github/workflows/ci.yml`: pull requests targeting main and pushes to main
run one Ubuntu 24.04 job, `Tests and Ruff`, with a 15-minute timeout and concurrency
cancellation for superseded runs. Python installation reads the repository's
`.python-version` (3.12), consistent with project and lock constraints. uv is fixed
to 0.13.7; `uv sync --locked --group dev` installs runtime/development dependencies
without updating the lock. Ruff lint/format and the complete pytest suite run with
`uv run --offline --no-sync`. Matplotlib uses Agg and runner-temporary configuration;
timezone is UTC and Python user-site packages are disabled.

Supply-chain/security review:

- Official checkout v7.0.1 and Astral setup-uv v10.3.3 are pinned to complete commit
  SHAs, verified against upstream documentation and action metadata. uv's binary
  version is also fixed. Future pin updates need upstream review, not floating tags.
- Token permissions are contents:read only; checkout does not persist credentials.
  Uses pull_request, never pull_request_target. No self-hosted runner, privileged
  container, secret context or deployment environment, shell interpolation of PR content,
  deployment, artifact upload or shared dependency/Python cache is configured.
- Bootstrap may download the pinned tools/Python and locked dependencies. Test code
  uses the existing offline mocks and explicitly synthetic fixtures; no real
  market-data credentials, personal .env files, broker endpoints or accounts are
  used. uv's offline option constrains uv, not arbitrary Python/native networking;
  this workflow is not an egress sandbox for hostile PR code.

Actual local verification:

- Ruby's installed YAML parser successfully loaded the final file. Static checks
  verified both event/branch filters, read-only permissions, runner, timeout,
  immutable action refs, credential/cache settings and exact run commands.
  Checked Python 3.12 constraints, uv 0.13.7 option compatibility and locked pytest/
  Ruff availability. No YAML/actionlint dependency was installed; actionlint and
  actual GitHub workflow execution were not available/performed locally.
- `UV_NO_EDITABLE=1 uv sync --offline --locked --group dev`: resolved 42 packages
  and checked 41 installed packages successfully, using the existing local cache.
  Local non-editable installation is the documented macOS workaround; all 39
  installed project Python files match source. CI uses uv's default installation.
- `uv run --offline --no-sync python -m pytest -q`, with CI's Agg/UTC/user-site
  settings and writable local temporary cache paths: **928 passed, 2,110 warnings,
  61.57 seconds**. Warnings are existing unsuppressed exchange_calendars/NumPy
  generic-timedelta deprecations.
- `uv run --offline --no-sync ruff check .` and
  `uv run --offline --no-sync ruff format --check .`: passed (71 Python files).
  Diff whitespace checks passed. No dependency, lock, existing test or application
  file changed; only the workflow and this CI milestone record are included.

Linux/GitHub result remains pending. macOS success does not establish Linux wheel,
native-library, POSIX filesystem/symlink, headless rendering or editable-install
compatibility. Hosted images and the repository's minor-only Python pin can receive
patch updates. Initial installation needs upstream availability; SHA pins and lock
hashes do not independently authenticate every upstream build dependency.

After explicit authorization to push, open a PR and verify GitHub accepts the
workflow and the Ubuntu job passes all steps with 928 tests. Check subsequent PR
updates and the main push trigger; consider requiring `Tests and Ruff` in branch
protection after the first successful run. These remote/billing/settings actions
were not performed. No push, PR creation, merge, purchase, Paper Trading, financial
accounting/strategy/admission change or broker connection occurred in this task.

Official references consulted:

- https://docs.astral.sh/uv/guides/integration/github/
- https://github.com/astral-sh/setup-uv/releases/tag/v10.3.3
- https://github.com/actions/checkout/releases/tag/v7.0.1
- https://docs.github.com/en/actions/reference/security/secure-use

## Phase 2D-D — canonical comparison audit remediation, 2026-11-07

Verified Darwin, clean `feature/phase2dd-admission-adapter` at `56b125d`, and
unchanged main at `1ba8803`. Read AGENTS and the independent Low-severity finding,
then created `fix/phase2dd-audit`. No real credential values or network endpoints
were accessed.

Reproduced the MSFT defect before editing implementation: replace normalized rate
string `"0.75"` with JSON number `0.75` and recompute dependent hashes; inspection
incorrectly returned RESEARCH_ONLY. The first 41 added cases ran against the old
implementation: **26 failed, 15 passed, 85 deselected, 8 warnings, 0.96 seconds**.
These include new policy/boundary checks as well as the original reproduction.

Replaced Decimal-to-string fallback with a deterministic type-tagged comparison
encoding for JSON strings, numbers, booleans, null, arrays and objects. Bounded
int/Decimal numbers use exact sign/coefficient/exponent tuples, removing trailing
zeros without context-dependent arithmetic. Numerically equal representations
and signed zero agree; strings remain distinct from numbers. Unsupported types,
binary floats, nonfinite values and out-of-bound precision/exponents fail closed.
The original MSFT mutation now returns REJECTED / normalized_divergence. Captured
bytes, artifact hashes and acquisition times are not rewritten. Dataset identity
keeps its existing JSON-native encoding, with a separate compatibility assertion.

Actual verification using the existing locked Python 3.12 environment:

- Final new regressions: **42 passed, 85 deselected, 18 warnings, 0.67 seconds**.
  Cases cover the full evidence mutation, JSON types, nested financial records,
  exact numeric equivalence/distinctions, large integers, extreme exponents,
  hostile Decimal contexts, unsupported values and stable dataset identities.
- An independent Fraction oracle agreed for **169 numeric pairs** at Decimal
  precision 3 and exponent bounds +/-9, including 64-bit-plus integers and
  Decimal exponents +/-1000. No float conversion or production hash was the oracle.
- Full `PYTHONPATH=src .venv/bin/python -B -m pytest -q -p no:cacheprovider`:
  **928 passed, 2,110 warnings, 59.76 seconds**. All previous 886 cases remain;
  the original 801 tests are byte-identical to main. AST comparison confirms all
  30 existing admission test functions are unchanged. Warnings remain existing,
  unsuppressed exchange_calendars/NumPy generic-timedelta deprecations.
- Ruff lint/format and `git diff --check` passed. Final formatting changed only
  line wrapping in the added test. No dependencies or lockfile changed.
- Rebuilt the existing non-editable local project package offline with
  `UV_NO_EDITABLE=1 uv run --offline --locked --reinstall-package alphaforge
  python -m pytest -q`: **928 passed, 2,110 warnings, 53.81 seconds**. All 39
  installed Python files match source bytes; no dependency download was needed.

Only admission comparison/identity serialization, its tests, ADMISSION documentation
and this progress record changed. Ledgers, strategies, execution/admission guards,
provider verifiers, publication, ingestion and configs are unchanged. Historical
first availability/authenticity stay UNVERIFIED; no execution permission is issued.
The documented concurrent-filesystem boundary and existing vendor/date/currency/
volume evidence gaps remain. No push, PR, merge, purchase, broker call, trade or
Phase 3 work occurred. Recommend independent focused verification before PR #7;
this remediation does not itself assert independent approval.

## Phase 2D-D — read-only evidence admission inspection, 2026-11-07

Verified Darwin, clean main synchronized with freshly fetched origin/main at
`1ba880371f2836dc84dd5592dc8a6f948e277c05` (Phase 2D-C merged through PR #6).
Read AGENTS, existing execution/action/indicator contracts, verifier/publication
code, relevant tests and documentation. Created `feature/phase2dd-admission-adapter`
from that baseline. No financial or execution interface change was required.

Added `verification.admission` with frozen request, decision, evidence-reference
and event-timing records. Explicit states are REJECTED and descriptive
RESEARCH_ONLY; EXECUTION_VERIFIED is reserved and cannot be constructed as a
Phase 2D-D decision. Execution eligibility is always false. The adapter returns
no frames, executable contracts or action schedules and is not connected to the
historical engine/research entry points. Those existing fail-closed guards remain
authoritative even for manually constructed contracts and forged source labels.

Inspection requires an isolated run directory, final COMPLETE marker, exact
inventory, bounded regular files, valid hashes, known legacy/v1 schemas and safe
paths without symlinks. PENDING, FAILED, malformed/ambiguous evidence and unsafe
paths are rejected. Provider pages are rebuilt in memory using existing bounded
JSON/numeric primitives; pagination, source/convention, query/time/provenance and
normalized/report consistency are checked without network, credential access or
filesystem writes. The hardened publisher and credential scanner are unchanged.

Prices reuse the existing XNYS/OHLCV validator and require exact requested sessions,
exact integer volumes and normalized Parquet agreement. Scheduled closes, DST,
early closes and next New York midnight are recomputed separately. Vendor daily
finalization remains unverified; missing old completion metadata is not repaired.
Company actions reuse existing normalization and issuer comparisons, reject
conflicts/missing required fields and retain process-date versus economic-date
distinctions. Issuer dates for the target event are never attached to another
quarter's event. The shared helper and sidecar identify different source files;
their source hashes are validated separately rather than incorrectly equated.

Every decision binds request/content identity, fixed source identifiers, artifact
references, timestamps and limitations. Optional independently retained manifest
pins detect otherwise consistent local provenance rewrites. A newly calculated
hash, self-consistent fabricated package, COMPLETE marker or claimed acquisition
mode does not authenticate a vendor. Historical first availability/authenticity
remain UNVERIFIED; unknown timestamps stay absent. Action coverage, NVDA date/
due-bill semantics, MSFT currency/declaration/gross-net uncertainties and SPY volume
differences remain explicit. No source discrepancy or vendor data was changed.

Actual verification:

- New deterministic/adversarial tests: **85 passed, 503 warnings, 11.87 seconds**.
  Tests exercise hashes/pins, forged reports/manifests, incomplete publications,
  paths/symlinks, duplicate JSON/events/sessions, missing/invalid observations,
  early close/DST, raw/normalized divergence, event date/ratio/currency issues,
  schema versions, future availability claims, read-only byte preservation and
  historical engine rejection before ledger/callback construction.
- Full `PYTHONPATH=src .venv/bin/python -B -m pytest -q -p no:cacheprovider`:
  **886 passed, 2,102 warnings, 60.53 seconds**. All 801 baseline tests remain
  unchanged/passing. Warnings are existing unsuppressed exchange_calendars/NumPy
  timedelta deprecations, triggered by the additional calendar-based checks.
- Ruff lint and format checks passed. No dependencies or lockfile changed.
- Rebuilt only the local project package offline with the locked environment;
  all 39 installed Python files match the tested worktree byte-for-byte. The new
  adapter imports from the separate site-packages installation without PYTHONPATH.
- Independently inspected the existing captured NVDA and MSFT packages: both
  REJECTED/failed_publication. The captured SPY package is REJECTED with
  daily_completion_evidence_missing. Forged EXECUTION_VERIFIED source labels
  reached no callbacks. Hashes of all 14 original files remained unchanged.
- Ledger, strategies, sizing, orders, risk, admission guard, existing verifier/
  publication modules, ingestion, configuration and all baseline tests are
  byte-identical to main. .env is ignored/untracked and its contents were not read.

See `docs/ADMISSION.md` for the architecture, consumer restrictions, reason codes,
version compatibility, temporal axes and security assumptions. No live API,
broker, purchase, trade, push, PR, merge or Phase 3 action was performed.

Remaining limits: structural research inspection is not independent market truth
or causal backtest permission. Fully rewritten unpinned evidence cannot be
authenticated. Static path/no-follow checks do not sandbox hostile concurrent
filesystem/process mutation or native Parquet exploits. Recommend independent
Astra review of these boundaries and adversarial tests before any PR; no
independent approval of Phase 2D-D or historical execution is implied here.

## Phase 2D-C — mixed-escape and final-marker remediation, 2026-11-07

Continued on clean `fix/phase2dc-audit` at `6b3699e`, with main `5224357`
unchanged. Read AGENTS, the independent final P4 finding and verification/publication
modules. No real credential-file read, authenticated API, broker endpoint, paid
service, push, PR action or merge was performed.

Two regressions were added before editing implementation: **2 failed, 32
deselected, 1 warning, 0.59 seconds**. The independent recovery oracle showed that
`echo "<mixed literal/Unicode-escaped dummy credential>" end` remained recoverable
in normalized output. A separate rename-plus-cleanup denial left COMPLETE.json
inside an incomplete directory. These were failures beyond the existing suite.

String-content scanning now decodes JSON escape tokens without wrapping the entire
value in quotes. Ordinary quotes and newlines cannot cause a failed wrapper parse
to skip mixed escapes. Unsafe text escape representations fail closed; harmless
Unicode and financial text are retained without changing provider bytes or values.
Pair-preserving duplicate rejection and nested/double-serialized checks remain.
Binary containers are searched for recoverable textual representations without
asserting that binary control bytes are JSON. Existing Parquet output regressions
and independent positive/negative synthetic binary-envelope cases pass.

Guarded evidence publication writes a scanned PENDING.json, publishes the directory,
and atomically promotes that marker to COMPLETE.json or FAILED.json last. Failure
before either rename cannot leave a final marker. Cleanup denial may leave safe
files and PENDING.json, including in a run-* directory after the first rename;
neither directory name nor a pending marker establishes completed publication.
Tests verify no new COMPLETE/FAILED marker survives these failures and that prior
valid reports remain byte-identical. Default unguarded research/backtest protocol
is unchanged. Failed manifest-write injection now targets PENDING.json.

Added 25 cases to the security module (57 total), covering the exact audit example,
mixed escapes in quotes/newlines/keys/nested and double-serialized data through both
verification entry points, malformed escapes, harmless Unicode/financial data,
synthetic binary content, and directory/marker rename with cleanup permitted or
denied. The independent test oracle scans actual file bytes, retains object pairs
and separately recovers Unicode escape tokens. It does not use production scanning
to determine whether output contains credentials.

Final verification:

- Security tests: **57 passed, 61 warnings, 3.06 seconds**.
- `UV_NO_EDITABLE=1 uv run --offline --locked python -m pytest -q`:
  **801 passed, 1,607 warnings, 41.97 seconds**. All previous 776 cases are retained
  and passing; no test function was removed. Warnings remain unsuppressed existing
  NumPy timedelta deprecations, with 20 additional occurrences from new tests.
- Ruff lint/format and `git diff --check` passed.
- Local non-editable package rebuilt offline and checked byte-identical to current
  source. No dependency, lockfile or project configuration change.
- P1 raw/cache binding, P2 malformed Unicode and P3 extreme Decimal regressions
  pass. Financial ledger, strategy, ingestion and historical admission files remain
  unchanged. Historical availability stays UNVERIFIED and execution admission false.
- Original NVDA/MSFT raw/normalized evidence hashes remain unchanged. .env remains
  ignored/untracked and was not opened. No generated evidence is included in Git.

Limitations: the scanner supports the documented representations, not arbitrary
encryption/obfuscation or hostile in-process mutation. Forced termination or an
unavailable filesystem can prevent deletion; the new pending-marker protocol avoids
asserting completion before the final rename. No historical source authenticity,
first-publication evidence or execution authorization is established. Recommend an
independent readiness review of the exact mixed-escape case and final-marker
failure paths before PR #6 integration; local verification is not independent
approval or merge authorization.

## Phase 2D-C — P4 duplicate-key security remediation, 2026-11-07

Continued on clean local `fix/phase2dc-audit` at `ce1a78a`, with main unchanged at
`5224357`. Read AGENTS, the independent post-remediation finding and relevant
verification/publication/tests. No real .env values, authenticated request, broker
endpoint, paid service, push, PR action or merge was used.

The independent regression was added before correction: **1 failed, 1 warning,
0.54 seconds**. Its pair-preserving recovery oracle proved a Unicode-escaped dummy
secret remained recoverable in normalized output despite FAILED status. The
malformed nested JSON string contained an earlier sensitive value followed by a
harmless value with the same key. Default json.loads discarded the earlier value
before the security traversal could inspect it.

The security parser now retains object pairs and rejects duplicate names, including
Unicode-equivalent keys, at every parsed level. Nested/double-serialized objects
are scanned before schema parsing; malformed nested objects fail closed. The
primary parsers still reject malformed top-level JSON without persisting responses.
Fixed diagnostics never copy the rejected response into reports.

Both verification writers check all assembled artifacts and each write. The
existing publisher gained an optional guard, used only by the verification tools:
it rechecks actual artifact bytes and inspects COMPLETE/FAILED manifest bytes
before writing the manifest. Guarded failure/rename errors and Python-level
interrupts clean up their own staging directory; prior published runs survive.
Default backtest/research publication behavior is preserved. Both verification
entry points convert publication I/O errors to a fixed safe failure code.

Added 32 tests covering root/nested/array duplicate keys, Unicode-equivalent names,
keys/values containing dummy credentials, serialized/double-escaped strings,
harmless overwrites, malformed input, safe valid JSON, manifest checks, I/O and
rename failure, interruption cleanup and preservation of prior experiments. Output
safety is asserted by an independent decoder that preserves all pairs, not by the
implementation's own detection function. Tests check the raw, normalized,
diagnostic and manifest artifacts and reject leftover partial directories.

Actual final verification:

- New security regressions: **32 passed, 41 warnings, 2.03 seconds**.
- `UV_NO_EDITABLE=1 uv run --offline --locked python -m pytest -q`:
  **776 passed, 1,587 warnings, 42.19 seconds**. All previous 744 test cases are
  retained/passing. Three existing test files update assertions for the stronger
  rejection code and removal of failed staging; no tests were removed.
- Ruff lint/format and `git diff --check` passed. Existing NumPy timedelta
  deprecation warnings remain unsuppressed; the new tests trigger 40 more.
- Local non-editable project installation rebuilt offline; installed Python source
  matches the worktree byte-for-byte. No dependencies or lockfile were changed.
- P1 raw/cache divergence, P2 Unicode failure reporting and P3 extreme Decimal
  regressions passed. Financial ledger, strategies, ingestion and Phase 2C
  admission files remain unchanged. The publisher extension is scoped by its
  optional guard. Historical availability remains UNVERIFIED.
- Original NVDA/MSFT evidence hashes were preserved. .env remains ignored and
  untracked and was not opened. Only intended code/tests/documentation are staged;
  no credentials, raw data or generated artifacts are included.

Limitations remain: field/hash consistency does not authenticate market truth,
initial historical availability or complete corporate-action coverage. The guard
does not authenticate an arbitrarily transformed/encrypted payload or defend
against malicious in-process code. Cleanup handles tested Python-level failures;
forced process termination or a filesystem refusing deletion cannot guarantee
cleanup. No historical execution admission is authorized. Recommend independent
PR #6 readiness review of the regression evidence and guarded publication path;
no independent approval or merge readiness is implied by these local test results.

## Phase 2D-C — independent audit remediation, 2026-11-07

Verified clean Darwin repository at audited `39cd75690706544c40f1ef867a09f844d6571750`,
with main unchanged at `5224357fd2034f6ce3600e4becf755c443dc4cf8`. Created local
`fix/phase2dc-audit`. Read the independent audit findings and existing engineering,
corporate-action and financial documentation. No broker, authenticated market-data
request, credential-file read, purchase, push, PR update or merge was performed.

Added four original reproductions before editing implementation: **4 failed,
1 warning, 0.63 seconds**. The failures independently showed:

| Defect | Before | After |
| --- | --- | --- |
| Raw rate 0.76, mutated cached rate 0.75 | PARTIAL with MATCH against changed cache | FAILED/raw_record_divergence; no comparisons; original raw retained |
| Isolated Unicode surrogate in record date | Uncaught UnicodeEncodeError before publication | Structured FAILED; escaped display and byte-identical raw evidence |
| Extreme subnormal Decimal split prices | Returned 100 despite unequal exact value | invalid_split_price; bounded inputs and exact Fraction products |
| Escaped synthetic credential echo | Response persisted without sensitive-response rejection | sensitive_response_rejected; no raw or normalized payload published |

Verification now rebuilds records from original page bytes, validates page/query/
token/time metadata and rejects mutable-record divergence. Explicit offline import
retains the supplied acquisition timestamp without network requests, records zero
new attempts, and separates source attempts. Injected transports do not claim an
observed live HTTP status. Authenticity and historical availability remain
UNVERIFIED; source integrity is not market truth or execution admission.

Only report display strings are escaped. Publication I/O failures use a fixed safe
error code and leave isolated incomplete staging; prior completed reports survive.
The shared credential guard checks decoded keys/values, nested serialized strings,
JSON escapes, URL and Base64 forms, with bounded nesting and a final artifact check.
An additional double-escaped Unicode-content case was reproduced as **1 failed,
44 deselected** before extending the same guard; it now passes in both parsers.

Final verification:

- Targeted corporate-action and existing Alpaca suites: **236 passed, 459 warnings,
  12.83 seconds**. New regression file contains 45 tests.
- `UV_NO_EDITABLE=1 uv run --offline --locked python -m pytest -q`:
  **744 passed, 1,547 warnings, 39.40 seconds**. All 699 original tests remain
  byte-identical and passing. Warnings are existing third-party NumPy timedelta
  deprecations, with no suppression.
- Ruff lint, format and `git diff --check` passed.
- A local editable reinstall was not recognized on a subsequent Python startup,
  causing 18 collection errors, not test failures. Restored the prior non-editable
  installation offline; all installed Python source files match the tested source.
  No dependency, lockfile or project configuration was changed.
- Financial ledger, corporate-action accounting, strategy, order execution and
  Phase 2C admission files remain unchanged. Original NVDA/MSFT evidence hashes
  were checked and preserved. .env remains ignored/untracked and was not opened.

Ignored synthetic failure evidence under `reports/phase2dc-audit-remediation/`:
`run-5e7e369c9bab49c2a8dd94f5aa4c20c3` (raw divergence),
`run-ec6272b24c274087a183a38c5fa7cb96` (Unicode), and
`run-757bad69e51741169991c30b4cb6d161` (credential echo).
Each FAILED inventory/hash was verified; no synthetic credential was persisted.

Remaining limitations: NVDA record-date/due-bill interpretation, MSFT missing
provider currency/declaration, gross-versus-net withholding, source authenticity,
complete action coverage and historical first availability remain unresolved.
No historical execution authorization is introduced. Recommendation for PR #6:
review this local remediation and its failing-before/passing-after evidence before
integration; no claim of independent re-audit approval or merge readiness is made.

## Phase 2D-C — corporate-action research prototype, 2026-11-07

Explicitly authorized this research-only phase. Verified Darwin, clean synchronized
main/origin/main `5224357fd2034f6ce3600e4becf755c443dc4cf8`, read AGENTS and the
corporate-action/backtesting/Alpaca documentation, and inspected the existing
financial modules. Created `feature/phase2dc-corporate-actions` from that baseline.
No existing financial/admission, strategy, ingestion, dependency or lockfile code
was changed. No historical adapter, broker/trading endpoint or new service added.

Added `verification.corporate_actions`, reusing the existing safe credential loader,
GET-only/no-redirect transport, bounded client configuration, numeric parser and
isolated report publisher. Scoped requests are the official Market Data
`/v1/corporate-actions`, with NVDA forward splits for June 2024 and MSFT cash
dividends for March-June 2024. Dates filter inclusive provider process_date, not
announcement/ex-date. `data_quality=all` exposes incomplete records for explicit
checking; even the documented complete filter does not guarantee complete fields.
Pagination, duplicate identities, unsupported types/terms, malformed dates/numbers,
currency, security identifiers, source conflicts and failures are handled without
repair or fabricated observations. CUSIP syntax/check digit and ISIN consistency
are mechanical checks, not independent issuer identity authentication.

Reports preserve raw bytes/page hashes, aware UTC acquisition, parameters,
normalized hashes, Git/software/source identity, issuer references and per-field
comparisons. Historical availability is always UNVERIFIED; schedule completeness
and execution admission are false. No provider process_date is turned into a
declaration or known_at timestamp. The documented API does not supply declaration
date. Failure reports use FAILED inventories, not successful COMPLETE manifests.

Actual bounded live reads: **two authenticated GET requests, both HTTP 200**, one
attempt/page each. No authenticated retry, follow-up or broker endpoint call:

- NVDA acquired `2026-11-07T21:17:56.293390+00:00`: one event, ratio 10:1 and
  ex/new-unit trading date June 10 agree. Provider record_date is June 7 versus
  issuer FAQ June 6. Provider payable June 10 is not silently equated with issuer
  distribution after June 7 close; nonempty due-bill terms are unsupported. Result
  FAILED, with individual matches/conflicts preserved.
- MSFT acquired `2026-11-07T21:17:56.572867+00:00`: two records; target selected
  by May 15 ex-date. Rate 0.75, May 16 record and June 13 payment agree with the
  issuer. Currency is absent (shown as null by the comparison) and declaration is
  absent from the documented schema;
  no USD/declaration default was inferred. Result FAILED. Gross/net cash semantics
  and withholding remain unverified.

Local ignored provider evidence:
`reports/corporate-action-verification/run-804cc07bb69247848de2365f3f851f3e/`
and `run-dd2e417fe7dd4627962a026a8df9d371/`. The acquisition-time dirty source
identity is retained; subsequent code/commit changes do not rewrite these records.
The original captured client records pages only after HTTP 200; the later aggregate
index makes that status evidence explicit without repeating or backdating requests.
Public issuer PDF/HTML and API documentation were separately acquired and hashed
under `reports/phase2dc-issuer-evidence/run-eec248acb0cd41498e373b58ff3e162d/`.

Added explicitly synthetic reconciliations using the unchanged low-level ledger,
not provider-created actions or BacktestEngine. Ten shares at 100 become 100 at 10,
retaining basis 1,000 and equity 2,000. For the dividend, 10*0.75=7.50 entitlement
remains receivable after an intervening sale; payment returns final cash to 2,000,
with realized -7.50 plus dividend income 7.50. Early/duplicate payments are rejected,
and an ex-open purchase earns no entitlement. Fractional split quantities and
mixed pre/post share-price units fail the neutral synthetic check. No claim is
made about original NVDA executable quotes or real account settlement/net cash.

Actual verification:

- Targeted offline tests: **86 passed, 3 warnings, 1.36 seconds**.
- `PYTHONPATH=src UV_NO_EDITABLE=1 uv run --offline --locked python -m pytest -q`:
  **699 passed, 1,547 warnings, 37.93 seconds**. All original 613 tests remain
  unchanged/passing. Warnings are existing third-party NumPy timedelta deprecations.
- Ruff lint/format checks passed. No new dependencies were installed.
- Offline project-package rebuild succeeded; installed new modules match the
  tested source byte-for-byte. No extra market-data call or dependency download.
- Original raw/normalized/provider/issuer inventories and hashes verified. Mocked
  repeated normalized outputs are byte-identical; prior experiments are preserved.

Concise report, separate synthetic accounting tables and evidence index:
`reports/phase2dc-summary/run-005d4984f769471ba5d9fb6a0be63c3b/`.
The earlier summary is preserved; the later clarification distinguishes an absent
currency key in the raw response from null in the field-comparison representation.
See `docs/CORPORATE_ACTION_VERIFICATION.md` for semantics and reproducible commands.
Next: independent Astra audit; obtain supplier clarification for the NVDA record
date/due-bill semantics and MSFT currency, plus independent security/publication
evidence. No current historical execution admission is justified. No push, PR,
merge, Phase 3, purchases or real trades were performed.

## Phase 2D-B — independent audit remediation, 2026-11-07

Verified Darwin, clean `feature/phase2d-alpaca-validation` at audited commit
`ad54c9e1787b94b8ee1b97cdcd94969e29b6d922`, and unchanged Phase 2C main baseline
`0a10bd731f8586303390f37533a8d6e136a75064`. Read AGENTS, verification source/tests,
corporate-action contracts and the independent audit. Created local branch
`fix/phase2d-audit` from the audited implementation; no main change, push or merge.

Added the three original regression cases before modifying implementation:
**3 failed, 35 deselected, 13 warnings, 0.74 seconds**. The client accepted a
16:01 New York same-day bar, tiny negative volume became accepted negative zero,
and an extreme JSON exponent escaped as `decimal.InvalidOperation`.

Corrections:

- P1: require an aware injected clock, the actual XNYS scheduled close, and the
  end of the last session's New York daily bucket. Early closes and DST are
  calendar/timezone driven. Neither elapsed bound authenticates vendor finality:
  all reports retain `vendor_finalization="unverified"`,
  `final_completeness=false`, and `execution_admission=false`.
- P2: validate original JSON integer/Decimal volumes before floating conversion.
  Reject negative, fractional, nonfinite, nonnumeric and out-of-int64 values;
  preserve exact integers through pandas/Parquet, including `9007199254740993`.
- P3: bound JSON numeric token length, coefficient precision and exponents; map
  expected Decimal/conversion errors to fixed structured failures. Reuse the
  isolated publisher with an optional failed-inspection manifest: failures use
  `FAILED.json` with hashes, never `COMPLETE.json`. The existing successful
  backtest/research default protocol and interrupted-staging behavior are retained.

Actual verification (offline, no real credentials loaded or new API calls):

- `PYTHONPATH=src .venv/bin/python -B -m pytest tests/test_alpaca_audit.py
  tests/test_alpaca_verification.py -q`: **105 passed, 457 warnings, 10.50 seconds**.
  All three original failures now pass; 41 new cases cover numeric boundaries,
  normal/early closes, both DST transitions, naive clocks, exact Parquet volumes,
  failed/successful inventories, prior-run preservation and Decimal context changes.
- `PYTHONPATH=src UV_NO_EDITABLE=1 uv run --locked python -m pytest -q`:
  **613 passed, 1,545 warnings, 37.30 seconds**. All original 572 tests remain
  unchanged and passing. Source-path selection explicitly avoids testing an older
  installed noneditable wheel. Warnings are the existing third-party generic
  NumPy timedelta deprecations; no warnings were suppressed.
- Offline `uv run --offline --locked --reinstall-package alphaforge` rebuild
  succeeded without new dependencies; both installed changed modules were checked
  byte-for-byte against the tested source.
- Ruff lint and format checks passed (**62 Python files**); `git diff --check`
  passed. Existing accounting, execution, corporate-action, strategy, ingestion,
  dependency and lockfile sources are unchanged, apart from the publisher's
  optional failed-inspection protocol.
- Original five-session SPY report inventory and raw/normalized hashes verified
  unchanged. Offline replay preserves every timestamp, OHLC and integer volume;
  no missing/duplicate sessions. New int64-volume Parquet is byte-identical on
  repeated serialization, SHA-256
  `ff8a7837472da1fd42df2c70a2f884383aa3d81bb96b75c2058f558f63a348d8`.
  Its hash intentionally differs from the archived float64-volume schema; the
  archived evidence was not rewritten.

Remaining limitations: vendor finalization, historical publication times,
independent execution-price authentication and complete corporate-action evidence
remain unverified. The June 1 SPY Alpaca/Yahoo volume difference of 108,407 shares
is unresolved and was not changed to force agreement. Historical execution stays
fail-closed. Review these fixes for PR #5 before any authorized integration;
no Phase 2D-C/Phase 3, broker access, trades, purchases or remote changes occurred.

## Phase 2D-B — bounded Alpaca verification prototype, 2026-11-07

Explicitly authorized SPY-only read-only data verification. Verified Darwin and
clean main `0a10bd731f8586303390f37533a8d6e136a75064` (merged PR #4), read AGENTS,
corporate-action/backtesting docs and progress, then created local branch
`feature/phase2d-alpaca-validation`. Confirmed project-root .env is ignored and
untracked without displaying its content. No main modification, push or merge.

Added an isolated verification module and offline synthetic HTTP tests. The client
uses only GET to the fixed official data.alpaca.markets SPY bars endpoint, with
explicit 1Day/SIP/raw parameters, no redirects, timeout/response/page/retry bounds,
and sanitized 401/403/429/network diagnostics. It handles the API's inclusive end
by converting local half-open New York intervals explicitly. Original response
bytes/page hashes, UTC acquisition, safe parameters, session labels, normalized
hash, coverage, software/code identity and failure statuses are captured in ignored
isolated reports. No headers, credentials or authenticated request objects are
stored. The normalized frame deliberately is not an execution/action frame.

Actual verification:

- Targeted synthetic/mock tests: **64 passed, 229 warnings, 5.64 seconds**.
- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q
  --junitxml=reports/phase2d-alpaca-tests.xml`: **572 passed, 1,319 warnings,
  32.11 seconds**. All original 508 cases remain, with original test files
  unchanged. Normal tests make no authenticated/network calls.
- Ruff lint passed; format check passed (**61 files**). Remaining warnings are
  the known exchange-calendars/NumPy generic-timedelta deprecations, unsuppressed.
- One bounded authenticated live inspection: **one HTTP request, one page, five
  bars**, acquired `2026-11-07T12:49:25.407803+00:00`. Requested local interval
  `[2026-06-01,2026-06-06)`; actual sessions June 1–5; missing=0, duplicates=0;
  OHLC/positive-price/nonnegative-volume/chronology validation passed. Daily UTC
  timestamps were all 04:00Z, New York midnight bucket labels, not trade times.
  Evidence: `reports/alpaca-validation/run-8ec7bc9c83f1404982bdde2a3b27be02/verification.json`.
- Separate-source corroboration used public Yahoo historical table index records
  and the original hash-verified local SPY Yahoo snapshot acquired November 6.
  Direct public history retrieval returned 429; Nasdaq's accessible page did not
  expose the requested rows. The June 1 close agrees at published cent precision,
  but is not bit-exact against the local Yahoo full-precision value. Volume differs
  by **108,407 shares**, about **0.24844%** versus Yahoo. No cause is established.
  This is partial corroboration with an unresolved discrepancy, not price
  authentication. A first comparison assertion incorrectly demanded full-precision
  equality to the public two-decimal close; inspection identified the precision
  difference, and the final report explicitly retains both values and compares
  only at the stated display precision. No source data was modified.
  Evidence: `reports/alpaca-corroboration/run-823bb4f76dd14889b1d5af6ec80f09a3/corroboration.json`.

No Yahoo price reversal, original-price fabrication or data repair. No existing
ingestion, strategy, accounting, execution admission or dependencies were changed.
No corporate-action endpoint was called; action completeness and historical
publication time remain unknown. Source checksums establish byte identity only.
The acquired response remains bound to its original precommit dirty Git/source
identity; no extra live request was made to manufacture clean provenance.

See `docs/ALPACA_VALIDATION.md` for operation, source references, fields/limitations
and the next evidence requirements. Next: resolve the volume discrepancy using
independent records and session/condition definitions, obtain action/availability
evidence and complete independent review before any separately authorized adapter
or historical admission change. Real historical execution remains closed. No
trading/broker endpoint, paid service, subscription, Phase 3 or performance claim.

## Phase 2C — security and audit remediation, 2026-11-07

Verified Darwin and a clean `feature/phase2c-real-data` at audited commit
`0287041092a4423c869b31830660e0445e7676be`. Read AGENTS, corporate-action docs,
source/tests and both independent audit findings. Created `fix/phase2c-audit`
from that commit; main is unchanged. No push, merge or new development phase.

Added the two original reproductions before implementation: **2 failed, 18 known
warnings, 7.37 seconds**. Unverified CSV execution did not raise; successive
corporate/plain exports shared one directory. After correction the same tests
passed: **2 passed, 15 known warnings, 7.23 seconds**.

P0: The former optional-contract path admitted arbitrary source labels. Labels,
hashes and URLs cannot authenticate origin inside Python. Introduced explicit
`run_synthetic` / `run_synthetic_research` demonstration APIs; their source checks
are consistency checks, not proof that numbers are synthetic. Historical `run`
and `run_research` share fail-closed preflight: require/validate a full contract,
then reject because no independently approved historical adapter exists. Forged
synthetic labels and self-authored HTTPS evidence cannot unlock historical mode.
No ledger or strategy callback is constructed/invoked on that path. Synthetic
reports/provenance are explicitly demonstration-only; public publishers refuse
historical source relabelling. The documented boundary does not pretend to prevent
malicious in-process Python code from feeding real numbers into a demo function,
constructing dataclasses, or changing private implementation.

P1: The low-level exporter overwrote common files but retained conditional files
such as corporate_actions.json. Extracted the existing Phase 2B staging/rename
protocol into shared `backtesting.publication`, used by both public exporters.
Every export has a unique run directory. Before publication, files must exactly
match a predefined inventory; missing/extra files and symlinks reject publication.
COMPLETE.json records expected paths, hashes, run ID and UTC timestamp. Interrupted
attempts remain .incomplete-*; old experiments and legacy root files are preserved.
Callers follow the returned summary/research path instead of assuming a flat output.

Verification actually executed:

- Targeted original financial/strategy/corporate suites plus new regressions:
  **311 passed, 1,011 warnings, 31.02 seconds**.
- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q
  --junitxml=reports/phase2c-audit-tests.xml`: **508 passed, 1,089 warnings,
  26.68 seconds**. This retains all 472 previous cases and adds 36 regressions.
  Existing tests were migrated to explicit synthetic calls, returned report paths
  and the new completion manifest; financial numerical assertions were retained.
- All warnings are existing exchange-calendars/NumPy timedelta deprecations;
  none were suppressed. The sandbox initially blocked uv cache locking; the
  approved retry completed without dependency upgrades.
- Ruff lint passed. Formatting initially flagged the longer synthetic API import
  in a Markdown code example; after correction the final check passed (57 files).
- Phase 1 ingestion/configuration and uv.lock are unchanged. Audited Portfolio,
  ExecutionSimulator, corporate-action contracts/accounting, sizing, indicators
  and performance mathematics are unchanged. The event loop only gains explicit
  admission; its economic ordering remains intact. Original accounting, terminal
  order, concentration, prefix-invariance and isolated research tests all pass.
- The standalone accounting example produced the expected $2,018 final cash in
  an isolated report. AST comparison confirmed the original event-loop body is
  unchanged after the new admission check/docstring. A hash-verified local NVDA
  snapshot was rejected before callbacks by both public engine paths, with both
  its truthful split-adjusted basis and a forged raw basis. No data was changed.

Real historical execution remains unavailable, including Yahoo snapshots. Review
this explicit API migration and publication protocol before PR integration. Future
historical enablement requires independent source/action verification and a reviewed
adapter bound to immutable evidence, not a caller-supplied trust flag. No broker,
live order, leverage, paid service, optimization or Phase 3 work was added.

## Phase 2C — explicit corporate actions and real-data gate, 2026-11-06

Explicit user authorization in the Phase 2C attachment. Verified Darwin, read the
engineering/backtesting/strategy rules and source, fetched origin/main, and started
from clean main `53de0ec78e5eef8fe67315dd855efdf7bdc4b925` on the new local branch
`feature/phase2c-real-data`. Main is unchanged; no push or merge was performed.

Implemented separate hashed execution/indicator/action contracts, integer-result
forward/reverse splits with explicit fractional rejection, terminal rejection of
old-unit pending orders, and ordinary USD dividend entitlement/receivables/payment.
The ledger, risk checks, strategy sizing, causal split-normalized history, benchmarks
and reporting reconcile the additional noncash asset and dividend income exactly
under the documented Decimal policy. Source revisions, ambiguous timestamps,
missing payment dates, mixed conventions and unexplained large gaps reject runs.
See `docs/CORPORATE_ACTIONS.md` for independent hand-calculated tables and limitations.

Actual verification:

- Focused original accounting/execution/research suites: **198 passed**, 352 known
  third-party warnings, 16.48 seconds.
- Initial new tests: 67 passed, 4 failed. All four differences were truncated
  windows' terminal `eligible_open_at_utc=None`, not changed historical decisions.
  Tests now compare every signal field except that explicit terminal-boundary
  eligibility difference; price-mutation comparisons still require exact equality.
  The corrected first batch passed all 71 tests; further cases increased new coverage
  to 80 tests, including separate compatibility-publication tests.
- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q
  --junitxml=reports/phase2c-tests.xml`: **472 passed, 962 warnings, 23.98 seconds**.
  All original 392 tests remain and every original test file is byte-identical.
  All warnings are the existing exchange-calendars/NumPy generic-timedelta
  deprecations; more calendar cases exercise the same paths. No warning suppression.
- Ruff lint passed; Ruff format check passed (**55 files**). `git diff --check`
  passed. AST comparisons confirmed audited `apply_fill`, `register_order`,
  `prepare_order`, and `finish_order` logic unchanged. Phase 1 source/configuration,
  ingestion, dependencies and uv.lock have no changes. The execution-risk change
  adds receivables to post-trade equity without adding buying power or stock exposure.
- The first sandboxed uv invocation could not write its existing cache; the
  approved invocation completed. No dependency upgrades or paid services were used.

Inspected installed yfinance parsing/adjustment code and original manifests,
cross-checked NVIDIA issuer documents, then ran the offline compatibility command
after synthetic tests passed. All five source/output hash checks passed: each
snapshot has 1,722 sessions, 2020-01-02 through 2026-11-06, zero missing/duplicate
sessions. Original files and dataset identities remain unchanged. NVDA's narrow
2024-06-06 through 2024-06-12 interval has five valid sessions and reported split
and dividend events, but its truthful split-adjusted price basis was rejected
before any signal or fill. Performance is explicitly unavailable.

**Real-data blocker:** no independently verified as-traded OHLCV series is available.
Yahoo `auto_adjust=False` does not restore original quotes; the issuer split/payment
dates do not supply missing price evidence or a full point-in-time dataset. No
back-adjustment reversal, raw relabelling or payment-date invention was attempted.
`python -m alphaforge.backtesting.compatibility --test-results reports/phase2c-tests.xml`
publishes isolated, Git-ignored reports with actual data/code hashes, Git dirty state,
acquisition/coverage, JUnit identity, source findings and the refusal. Rerunning
after the local commit records the final clean commit without changing source.

Unsupported cases include cash-in-lieu/fractional ownership, special distributions,
mergers/spinoffs, taxes, non-session payments and settlement. The new contracts are
caller attestations, not automatic authentication of vendor truth. The next step
is independent review of the synthetic implementation and sourcing verified raw
prices plus complete action/availability evidence; real backtesting is not ready.
No broker, live trade, leverage, optimization or Phase 3 implementation was added.

## Phase 2B — audit remediation, 2026-11-06

Explicitly authorized targeted remediation of the three confirmed Phase 2B audit
findings. Verified Darwin, clean `feature/phase2b-strategy-engine` at
`e8decf509dd976c207210609cbb9f9dd0ec53b21`; created local branch
`fix/phase2b-strategy-audit`. Read engineering/backtesting/strategy instructions
and the independent temporary audit report. No main change, push or merge.

Added three regression tests before changing implementation. Actual pre-fix run:
**3 failed, 19 known warnings, 7.73 seconds**. Reproduced $400 rather than feasible
$600 aggregate holdings, retained QQQ artifacts after a SPY-only export, and an
export-time rather than run-time source digest. These failures were not suppressed.

Corrections:

- Close-marked portfolio-aware entry sizing includes existing holdings, queued
  buys, costs, all-symbol weights and gross exposure. Sales reserve costs without
  lending unfilled proceeds/exposure capacity. Phase 2A remains final authority.
- Reports stage under `.incomplete-*`, then publish complete isolated `run-*`
  directories with artifact hashes and a completion manifest. Previous exports
  remain untouched; unavailable references are explicit. Interrupted attempts
  cannot be treated as published results.
- Frozen run-time provenance includes Git HEAD/dirty status, all project source
  hashes, custom strategy source availability, lock/dependency identity, canonical
  configuration, data source/hash/coverage and execution assumptions. Exports add
  their real UTC generation timestamp and unique identity without re-reading code.

Targeted actual run: **71 passed, 349 known warnings, 15.92 seconds**. All three
original regressions now pass. Additional cases cover multi-asset costs, existing
and pending holdings, maximal feasible quantities against independent executor
enumeration, sale-cost reservation, interrupted export/retry, artifact integrity,
Git clean/dirty/unavailable state and provenance freezing. One original Phase 2B
test was updated for intentionally unique report paths/timestamps while preserving
economic/report-artifact determinism assertions. Phase 1/1.5/2A files unchanged.

Final actual verification:

- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q`:
  **392 passed, 425 warnings, 12.21 seconds**. All prior 365 tests remain present;
  27 new regression cases were added. Accounting, causal prefixes, next-open
  timing, terminal IDs and corporate-action rejection regressions still pass.
- Warnings remain at the two existing exchange-calendars/pandas generic-timedelta
  deprecation sites. Occurrence counts depend on calendar cache reuse; no warning
  suppression, new category or project-owned warning was introduced.
- Ruff lint passed; formatting passed for **49 Python files**. `git diff --check`
  passed. No dependency changes. Scoped Git comparison against `e8decf5` confirmed
  no changes to Phase 2A source/tests, data ingestion, original CLI/configuration
  or lockfile.
- Four offline strategy examples completed with all five synthetic symbols and
  both reference benchmarks. Each new export's manifest verified all **23**
  artifacts; dataset coverage and installed-source/checkout identity matched.
  The snapshots truthfully record the pre-commit dirty working tree. Previous
  report artifacts were preserved; generated reports remain Git-ignored.
- Hand-calculated accounting regression still ends at **$1,994.80**, fees **$5**,
  net P&L **-$5.20**. The repaired exposure example buys QQQ=4 and SPY=2 at $100,
  holdings **$600** and equity **$2,000**, with no rejected/repeated orders.

Remaining limits: sizing is a close-price estimate, conservative around pending
sales, and cannot guarantee execution after gaps. Report identities/timestamps
vary intentionally; financial payloads remain deterministic. Incomplete staging
directories are retained for diagnosis and require manual retention decisions.
Provenance is not a sandbox for arbitrary custom callback state or monkey patches.
Existing adjusted-price/corporate-action prohibitions, settlement/liquidity limits
and the Phase 3 boundary remain unchanged. Verified fixes are for local commit
only; no push, merge, spending or broker connection is authorized by this milestone.

## Phase 2B — strategy framework implemented and verified, 2026-11-06

The user explicitly authorized Phase 2B via the task attachment. Verified Darwin,
repository root and Python 3.12.16; clean main at `22c848d` includes merged Phase
2A and `03d0f30`. Created `feature/phase2b-strategy-engine`. No Phase 3 approval
is inferred. Phase 1/1.5 and Phase 2A modules, tests, configurations and lockfile
remain unchanged.

Added causal SMA trend, prior-high breakout/prior-low exit, Wilder RSI and sample
z-score mean-reversion models, independent descriptive SPY regime classification,
close-only whole-share sizing, the existing engine callback integration, explicit
XNYS signal/eligibility timestamps, descriptive metrics and benchmark reporting.
Yahoo adjusted data and corporate actions still fail at the original engine
boundary. Default holdout begins 2027-01-01; this period is not evaluated.

Targeted actual verification before final boundary additions: **99 passed, 217
known third-party warnings**, 4.02 seconds. An initial test left one too few
sessions for liquidation after an expected opening-gap rejection; the fixture
was extended rather than bypassing engine limits. Unfilled benchmark entries now
produce explicit unavailable comparisons instead of mislabelling cash as exposure.

The offline four-model, five-symbol fixed synthetic demonstration actually ran
and generated reports under ignored `reports/strategies/`, including SPY/QQQ
reference runs. These results are illustrations, not market evidence or parameter
optimization. Detailed math, API, timing and methodology are in `docs/STRATEGIES.md`.
New spending: USD 0.

### Final actual verification

- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q`:
  **365 passed, 320 warnings, 6.80 seconds**. The original 259 tests remain
  unchanged and passing; 106 new cases exercise indicator math, strategy rules,
  timing, sizing, regime filters, metrics, rejection behavior and reproducibility.
- All warnings were inspected: 240 additional occurrences come from the same
  existing exchange-calendars/pandas timedelta-construction path while testing
  different calendar windows. The other 80 are the pre-existing warnings. No new
  category or project-owned warning was introduced; no warnings were suppressed.
- `UV_NO_EDITABLE=1 uv run ruff check .`: passed.
- `UV_NO_EDITABLE=1 uv run ruff format --check .`: passed, 47 Python files.
- `git diff --check`: passed. Scoped comparison against main found no changes
  to Phase 1/1.5, Phase 2A, original tests, configurations or dependencies.
- `UV_NO_EDITABLE=1 uv run python -m alphaforge.strategies.example`: passed for
  all four fixed models using all five symbols and both reference benchmarks.
  Reports were refreshed after the final source build and remain Git-ignored.
- Prefix truncation and future-suffix mutation tests passed for all four models.
  Signal times include July 3's early close and skip July 4 for next-open eligibility.
  Repeated research runs, caller Decimal-context changes and report byte-identity
  tests passed. The reserved 2027 period was not accessed by demonstration or tests.
- Independent return/Sharpe/Sortino/episode-statistic checks use synthetic known
  cash flows and Python's standard mathematical/statistical functions. Partial
  position sales count as one completed episode, not multiple artificial trades.

### Limits and next action

Current Yahoo adjusted data and all nonzero corporate actions remain rejected
for executable research. Results are synthetic functional demonstrations only;
no profitability, parameter optimality or statistical significance is claimed.
Annualization assumes 252 sessions, zero risk-free/target returns and daily-close
sampling; undefined metrics and missing/unfilled references report explicit reasons.
Opening gaps can reject close-sized orders, and model targets do not guarantee fills.
Settlement, liquidity and partial execution fills retain Phase 2A limitations.

Review the local implementation and methodology before authorizing a push. Phase 3
statistical validation or holdout evaluation requires separate authorization. No
broker, live trade, paid service, parameter search, push or merge was introduced.

## Phase 2A — financial audit remediation verified, 2026-11-06

Verified Darwin and implementation HEAD `80dc5af`; created local branch
`fix/phase2a-financial-audit` from that commit. Preserved the preceding audit's
uncommitted progress entry. No ingestion, configuration or dependency changes.

Added the three original audit regressions before editing implementation. Actual
pre-fix run: **3 failed, 4 known warnings, 0.53 seconds**. Failures reproduced
$2,005 ending cash after partitioned sales, an erroneously accepted concentration-
breaching buy, and successful resubmission of a rejected order ID.

Implemented exact sub-cent principal/cash/marks, fixed purchase-pool allocations
at 24 decimal places with complete-close residual release, all-position projected
risk checks and a per-Portfolio terminal order registry shared by engine/direct
execution. Reports disclose rounded cash plus retained residual without changing
the ledger. The isolated Decimal context is raised to 80 digits for allocation
intermediates; fees remain cent-rounded per filled order.

Expanded targeted run actually passed **127 tests, 4 known warnings** in 0.81
seconds. Three pre-existing backtesting expectations were updated for the corrected
partial-sale precision, terminal rejection behavior and Decimal JSON representation.
Their original checks remain covered. All original 132 Phase 1/1.5 tests and files
remain unchanged; 35 financial audit regression cases were added.

### Final actual verification

- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q`:
  **259 passed, 80 warnings, 3.07 seconds**. The extra three occurrences versus the
  previous 77 are from the existing exchange-calendars/pandas generic-timedelta
  deprecation; there are no new warning categories or project-owned warnings.
- `UV_NO_EDITABLE=1 uv run ruff check .`: passed.
- `UV_NO_EDITABLE=1 uv run ruff format --check .`: passed, 34 Python files.
- `git diff --check`: passed. A scoped diff against 80dc5af confirmed no change
  to data ingestion/storage/validation, Phase 1 CLI/config/plotting, configurations,
  `pyproject.toml`, `uv.lock`, or original Phase 1/1.5 tests.
- Original regressions after correction: constant $1.005 with 1, 2 or 1,000
  sell orders ends at **$2,000**, zero realized P&L; concentration-breaching QQQ
  buy is rejected; rejected ID remains terminal even with a new executor instance.
- Separate offline hand calculation using prices 100/120/90, 100 bps adverse
  slippage and fees $1+$0.10/share matched every daily cash/quantity/cost/P&L/equity
  field. Final equity **$1,994.80**, realized P&L **-$5.20**, fees **$5.00**.
- Evidence: ignored `reports/phase2a-financial-audit-remediation.md` and
  `reports/financial-audit-remediation/`, with synthetic prices, exact engine logs,
  source/output hashes, software versions and a UTC generation timestamp.

### Remaining limits

Cost allocation uses a fixed 24-decimal policy rather than infinite rational
precision; residuals stay in booked cost and are fully released at liquidation.
Fees remain per-order and can legitimately differ when order partitions differ.
Corporate actions, adjusted-price execution, real settlement timing, liquidity,
partial execution fills and concurrent order routing are still unsupported.
All tested partial sales are fully filled smaller orders. No push, merge, Phase 2B,
paid service, broker connection or real trade was performed.

## Phase 2A — independent financial review, 2026-11-06

Reviewed implementation commit `80dc5af` without changing implementation or test
source. Targeted actual result: **92 passed, 4 known third-party warnings** in
0.79 seconds. Independent synthetic probes reproduced (1) $5 artificial profit
from per-order cent rounding at an unchanged $1.005 price, (2) a new buy's fee
pushing another holding above its weight limit, and (3) reuse of rejected order
IDs when calling the execution component directly (not through the engine loop).
An independently hand-calculated buy/partial-sale/full-sale sequence matched the
engine exactly: final equity $1,994.80, realized P&L -$5.20, fees $5.00.

Detailed reproducible examples, severities, proposed fixes and scope limits are in
the local ignored `reports/phase2a-independent-review.md`. These findings remain
unfixed; no push, merge or Phase 2B work was performed. This is internal review
evidence and does not imply third-party approval.

## Phase 2A — implemented and locally verified, 2026-11-06

The current user task explicitly authorizes Phase 2A only. Local environment
verification returned Darwin, Python 3.12.16 and a clean main branch at c270487,
which contains the merged Phase 1.5 changes. Work is isolated on
`feature/phase2a-backtesting-core`; no push, merge or Phase 2B is authorized.

Implemented a standalone event-driven simulation package with a Decimal ledger,
next-open execution, configurable research limits, immutable signal contexts,
performance/benchmark metrics and local reporting. Existing pipeline code and
dependencies are unchanged. Design decisions and unsupported corporate-action
and Yahoo execution conventions are documented in `docs/BACKTESTING.md`.

First targeted verification actually ran: **79 synthetic backtesting tests passed**,
with four existing third-party NumPy/pandas/calendar deprecation warnings. Ruff
identified import ordering and Python 3.12 type-parameter style issues; these were
corrected and the new files formatted. Further boundary tests were then added.

### Actual final verification

- `UV_NO_EDITABLE=1 uv run --reinstall-package alphaforge python -m pytest -q`:
  **224 passed, 77 warnings, 2.97 seconds**. The original 132 tests remain
  unchanged and passing; 92 new cases cover accounting and execution behavior.
- All warnings were inspected. The extra three calendar-construction occurrences
  and the prior 74 warnings come from the same existing third-party timedelta
  deprecation paths in exchange-calendars/pandas with NumPy 2.5.4. No new warning
  type or project-owned warning was introduced; no warnings were suppressed.
- `UV_NO_EDITABLE=1 uv run ruff check .`: passed.
- `UV_NO_EDITABLE=1 uv run ruff format --check .`: passed, 33 Python files.
- `git diff --check`: passed. Original pipeline source, configs, lockfile and test
  files are unchanged. Local package rebuild uses the documented non-editable
  workaround; no dependency versions were changed or downloaded for this task.
- `UV_NO_EDITABLE=1 uv run python -m alphaforge.backtesting.example`: successful
  offline illustrative run. Ending equity/cash **$2,018**, realized P&L **$18**,
  fees **$2**, return **0.9%**. This is synthetic accounting evidence, not real
  market performance. Summary, order/trade/event logs, snapshots, equity CSV/PNG
  were written under ignored `reports/backtesting/illustrative/`.
- Repeated-run, caller Decimal-context isolation, symbol-order determinism and
  byte-identical report-export tests passed.

### Limitations and next action

Corporate actions and current Yahoo adjusted data are explicitly rejected before
simulation, rather than incompletely accounted for. No new raw-price provider,
settlement model, partial-fill/liquidity model, forced liquidation, stop order or
intraday risk model is implemented. Cash sale proceeds are immediately reusable
within the simulation. See `docs/BACKTESTING.md` for precise assumptions.

Review the local commit and financial conventions before authorizing a push or
further work. Phase 2B remains outside scope. No spending, broker connection or
live order occurred. Research capital and the development budget remain separate.

## Phase 1.5 — data upgrade, 2026-11-06

Phase 2 remains unapproved and unimplemented. Work is on
`feature/phase1-data-upgrade`; no paid service, broker connection or trade was used.

### Changes and warning diagnosis

- Preserved `configs/phase1.toml` byte-for-byte. Added independent rolling research
  configuration and ignored `data/research/` storage.
- Resolve the latest completed XNYS session using UTC cutoff and scheduled closes,
  including early closes and DST. Resolve once per command and record the cutoff
  and exclusive bounds in ingestion/report evidence. Never truncate vendor gaps.
- Added offline quality reporting and automatic post-ingest reports, including
  failed refreshes. Existing source separation, actions, hashes and validation are
  reused. Reports explicitly distinguish unavailable coverage from zero missing.
- Reproduced **121 passed / 58 warnings** using `PYTHONPATH=src` while diagnosing
  the local installation. Two warnings originated in test `pd.Timedelta(hours=1)`
  calls; explicit `np.timedelta64(1, "h")` values removed both.
- The unchanged 121-test suite then passed with **56 warnings**. These originate
  from `exchange_calendars/exchange_calendar.py:65` (one import-time warning) and
  `exchange_calendars/utils/pandas_utils.py:60` (55 calendar-construction warnings).
  Their pandas 2.3.3 scalar constructors reach the generic timedelta path deprecated
  in NumPy 2.5.4. See the [NumPy datetime documentation](https://numpy.org/doc/stable/reference/arrays.datetime.html).
  No warning filters, monkey patches, dependency changes or third-party edits were
  introduced. New calendar tests increase occurrences, not warning categories.
- Added synthetic report-failure coverage and deterministic close-boundary tests
  for pre/post close, weekends, holidays, early closes, DST and naive cutoff rejection.

### Actual local verification

- `uv sync --locked` succeeded but did not fix the pre-existing local editable
  import issue. Reinstalled only the local package in non-editable mode using
  existing dependencies; `uv.lock` is unchanged. Subsequent commands used
  `UV_NO_EDITABLE=1`; rebuild the local package after source edits in this mode.
- Full suite: **132 passed, 74 deprecation warnings** (all in the two third-party
  locations above). All original 121 tests remain present and passing.
- Ruff lint and formatting checks passed (23 Python files); `git diff --check`
  passed. Real research ingestion, offline validation and plotting succeeded.
- Real acquisition: **2026-11-06 22:52:18–22:52:19 UTC**, after the November 6
  XNYS close. Resolved request: **[2020-01-01, 2026-11-07)**. Each of SPY, QQQ,
  NVDA, AMD and MSFT has **1,722 rows**, first/last **2020-01-02 / 2026-11-06**,
  with **0 missing**, **0 duplicate** sessions and no dataset validation warnings.
  Total: **8,610 rows**. Dividend events: 27 each for SPY, QQQ, NVDA, MSFT; AMD 0.
  NVDA has two split events; the other symbols have none in this interval.
- Evidence: `reports/research/data-quality.md`, companion JSON, validation JSON,
  chart metadata and raw/processed manifests. All are local and Git-ignored.
- This local checkout initially contained no original market snapshots. The old
  request configuration was preserved; prior snapshot hashes were not independently
  reproduced. New research snapshots have verified source and output hashes.

### Limits and next action

Yahoo history can be revised and is not point-in-time data. Close-time eligibility
does not guarantee vendor finality; successful checks establish structural coverage,
not independent price accuracy. Retain immutable snapshots and pin resolved bounds
for experiments. Review the branch and reports; any push, merge or Phase 2 work
requires further user authorization. New purchases: **USD 0**.

## Phase 1 — completed, 2026-11-06

Phase 1 acceptance criteria are met. Phase 2 has **not** started and requires
explicit investor approval. No live account, broker SDK, order submission,
strategy, backtest, or paid service was introduced.

### Implemented

- Python 3.12 package, CLI, Git repository, persistent engineering rules, and
  direct/transitive dependency lockfile.
- Configurable yfinance daily-history adapter with bounded retries and JSON logs.
- Strict OHLC, numeric, duplicate, symbol, timezone, corporate-action, and full
  XNYS session-coverage checks; no price filling or silent date truncation.
- Separate raw and processed Parquet snapshots, provider parameters, UTC acquisition
  times, software versions, adjustment conventions, SHA-256 integrity checks,
  immutable version identifiers, and atomic latest pointers.
- Exact-range cache reuse and conservative incremental extensions. Changed overlap
  or new corporate actions trigger a complete refresh. Invalid source snapshots
  are retained for diagnosis and do not replace a valid processed version.
- Adjusted-price comparison chart, dataset-linked chart metadata, offline
  validation, and automated synthetic tests.
- Run instructions, architecture, research decisions, and development budget ledger.

### Real provider run

The requested interval is **[2020-01-01, 2025-01-01)**. Actual first/last sessions
are **2020-01-02 / 2024-12-31**. Source: Yahoo via yfinance, downloaded on
2026-11-06; exact UTC timestamps appear in source manifests. These are real
provider observations, separate from synthetic unit-test fixtures.

| Symbol | Rows | Missing sessions | Duplicate sessions | Dividend events | Split events |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 1,258 | 0 | 0 | 20 | 0 |
| QQQ | 1,258 | 0 | 0 | 20 | 0 |
| NVDA | 1,258 | 0 | 0 | 20 | 2 |
| AMD | 1,258 | 0 | 0 | 0 | 0 |
| MSFT | 1,258 | 0 | 0 | 20 | 0 |

Total: **6,290 validated rows**. All five datasets align on the same sessions.
No validation warnings were returned for these datasets. NVDA's 4:1 split on
2021-07-20 and 10:1 split on 2024-06-10 were preserved in the action column.
The generated `reports/normalized_prices.png` uses adjusted close normalized to
100, with a labeled logarithmic axis. It is not a strategy-performance report.

The first integration attempt exposed a calendar-boundary bug when a request
starts on a holiday. Calendar construction was padded, regression tests were
added, and the complete real download/validate/plot pipeline then succeeded.
Rejected raw versions and their failure metadata remain available locally.

### Actual verification

Commands were run from the repository root. This managed environment has a
read-only home, so `UV_CACHE_DIR=/workspace/work/uv-cache` and
`MPLCONFIGDIR=/workspace/work/matplotlib` were used where needed. Portable
project-local cache settings are documented in README.md.

| Check | Actual result |
| --- | --- |
| `uv lock` then `uv sync --locked` | Successful resolution and installation |
| `uv run alphaforge run --config configs/phase1.toml` | Successful real download, validation and plot for all five symbols |
| `.venv/bin/pytest -q --junitxml=reports/test-results.xml` | **121 passed**, 58 deprecation warnings, 3.89 seconds |
| `.venv/bin/ruff check .` | Passed |
| `.venv/bin/ruff format --check .` | Passed; 19 Python files formatted |
| `git diff --check` | Passed |
| `uv build --out-dir /workspace/work/dist` | Source distribution and wheel built successfully |
| `UV_PROJECT_ENVIRONMENT=/workspace/work/alphaforge-clean-venv uv sync --locked` | New virtual environment installed successfully |
| Clean-environment `alphaforge --help` | Exit 0; all four CLI commands registered |
| Real-data cached `run`, provider fetch patched to raise on any call | Exit 0; all five cached, **zero provider fetches** |
| SHA-256 comparison before/after cached plot regeneration | **Byte-identical PNG** |

Tests cover normalization, holidays and exceptional closures, invalid prices,
duplicates, incomplete sessions, raw preservation, hashes, cache mismatch and
corruption, failure isolation, incremental lineage, revision/action-triggered
full refreshes, provider retries, CLI exit status, and chart alignment/math.
The 58 warnings concern NumPy generic timedelta deprecation through pandas and
exchange-calendars, including two test expressions. They are not suppressed;
no test failed. Review compatibility before future dependency upgrades.

Local evidence: `reports/test-results.xml`, `reports/initial-ingestion.json`,
`reports/cache-verification.json`, `reports/validation.json`,
`reports/normalized_prices.metadata.json`, plus per-symbol data manifests.
Generated evidence and market data are excluded from Git.

### Limits and budget

- No external network or package-installation blocker remains.
- Structural validation is not independent market-data verification. Yahoo
  historical prices can be revised and are not point-in-time executable quotes.
- Incremental overlap checks cannot detect arbitrary older vendor revisions;
  periodically perform a full refresh and retain exact experiment snapshots.
- The selected surviving universe does not eliminate survivorship bias.
- Provider adjustment metadata currently describes Yahoo. Add vendor-specific
  conventions before activating any different provider adapter.
- No profitability, statistical significance, or trading-readiness claim is made.
- **New purchases: USD 0.** No subscription, extra credits, or paid hosting was
  bought. Existing platform/account usage charges are not observable here.

### Next task

After explicit investor approval, implement the Phase 2 deterministic daily-bar
portfolio-accounting core with next-session execution and synthetic accounting
tests before interpreting any strategy performance.

## Dashboard V0.1 — Stage 1B local frontend foundation (2026-11-12)

This is a frontend-only milestone, not Phase 2 research or execution approval.
Work was performed in the dedicated `AlphaForge-dashboard-v0.1` worktree on
`feature/dashboard-v0.1`, with an initially clean working tree at
`426ecc34078d5e10a34bfa29e82ace40cfea15db`. No commit was made.

Implemented an isolated `dashboard/` React/TypeScript/Vite application with four
Simplified Chinese pages, reusable cards/table/empty states, centralized design
tokens, responsive sidebar navigation, light/dark/system appearance, keyboard
focus handling and reduced-motion support. All missing financial/service data is
explicitly unknown, unavailable or not connected. No synthetic financial data,
market-data access, API, brokerage connection or order controls were introduced.

Actual verification: the standard-library offline source/lock guards passed
(56 locked package entries, 12 production TS/TSX sources). A locally bundled
TypeScript 5.9.3 parser reported no syntax diagnostics for all 14 TS/TSX files;
supplemental assertions against the actual production pure modules passed route
fallback, research-scope boundaries, theme resolution and storage failure cases.
Ruff check and format check passed. `git diff --check` passed.
The new source-guard script initially needed formatting and was fixed and rechecked.

External blocker: this shell has no Node.js or npm and no user npm cache.
`npm ci --offline`, `npm run typecheck`, `npm test` and `npm run build` each failed
to start with exit 127. No npm test/build pass, browser preview, screenshot,
visual/accessibility acceptance or independently audited result is claimed.
The frontend lockfile was derived offline from an existing local template lock,
preserving source versions and hashes; npm installation verification remains
pending. No dependency download or external service was accessed.

See `dashboard/README.md` for architecture, local instructions and the manual
verification matrix; `dashboard/VERIFICATION.md` records actual checks, limits and
the independent Astra High source-audit handoff. Runtime acceptance remains
blocked on provisioned offline frontend tooling. Broker, Risk, Kill Switch,
Contract A/B, execution and existing calculations remain untouched. No spending,
commit, push, PR, merge or deployment occurred. Stage 1B stops for review.

### Stage 1B targeted visual repair (2026-11-12)

The initial preview failed visual acceptance. CSS import paths and selectors
were present, but Vite's injected inline style elements conflicted with the
HTML `style-src 'self'` policy. Replaced JavaScript CSS imports with ordered
same-origin stylesheet links, keeping CSP intact. Added intrinsic SVG dimensions
and CSS size ceilings, keyboard-focus-only skip-link visibility and a matching
small icon height. No redesign, dependency addition or data-state change.

Node/npm and dependencies are now available. Actual verification: typecheck
passed; all 10 frontend tests passed; production build passed. Vite transformation
assertions and live local HTTP checks confirmed external CSS loading. Browser
automation reported an unavailable access host, so desktop/mobile visual review,
computed icon sizes and interactive theme/focus verification remain pending.
See `dashboard/VERIFICATION.md` for detailed results and sandbox listener limits.
No Python trading modules, brokerage access, credentials or execution were used.
No commit, push, PR or merge occurred. Targeted repair stops pending visual review.


### Dashboard Stage 1E final verification (2026-11-12)

Verified the dedicated Dashboard worktree, `feature/dashboard-v0.1`, remote
`liltonyli/AlphaForge`, and HEAD/base
`426ecc34078d5e10a34bfa29e82ace40cfea15db`. The prior uncommitted delivery remains
26 new Dashboard files and the tracked progress update. Stage 1E changes only
Dashboard README/verification documentation and this progress entry. Ignored
caches, build/test output and node_modules were enumerated and excluded.

Evidence is explicitly separated: the user reports an independent Astra High
CONDITIONAL audit (AUD-01 MEDIUM, AUD-02 LOW); the operator reports nine Chrome
manual PASS checks (1440px/four pages, 768px, 320px/menu, light/dark/system,
keyboard interaction, skip-link/Escape, normal console/CSP, refresh/history,
200% zoom). These operator observations close AUD-01's manual acceptance gap
locally, without claiming independent automated browser verification or changing
the historical independent audit verdict. Independent browser automation remains
NOT VERIFIED. AUD-02 is accepted as a nonblocking Vite development error-overlay
limitation under unchanged strict CSP; no unsafe-inline/unsafe-eval is added.

Developer final regressions actually passed using inspected scripts and
`npm --ignore-scripts --offline`: typecheck; all 10 tests (0 failures/skips);
production build (Vite 8.0.13). The standard-library offline source guard passed
(56 lock entries, 12 production TS/TSX files). Git tracked-diff and all-candidate
whitespace/scope checks passed. Production/config/test hashes were unchanged by
this documentation-only finalization. No lifecycle hooks or installation ran.

No blocking finding remains for a Stage 1 frontend commit and PR review with
limitations disclosed. Fresh offline installation, independent automation,
full accessibility, cross-browser and dependency vulnerability assessment remain
unverified. This is not deployment, trading or Phase 2 approval. Exact candidate
inventory, ignored-file snapshot, audit dispositions and evidence attribution are
in `dashboard/VERIFICATION.md`. No financial/safety module, credentials, network
capability, broker connection, other worktree or stash was changed. No commit,
push, PR or merge occurred.

### Dashboard Stage 1F pre-delivery verification (2026-11-12)

GitHub `refs/heads/main` was queried directly before delivery and still equals
the expected base `426ecc34078d5e10a34bfa29e82ace40cfea15db`. The dedicated
Dashboard worktree and feature branch match the approved scope. All 24
non-document candidate files match the verified Stage 1E hashes; the complete
candidate inventory remains 26 Dashboard files plus this progress document.

Actual final frontend checks passed with `npm --ignore-scripts --offline`:
typecheck, 10 tests (0 failures/skips), production build (Vite 8.0.13). The offline
source guard, candidate scope, credential-pattern and whitespace checks passed.
No dependencies were installed and no brokerage services were accessed.

The existing `.github/workflows/ci.yml` runs Python tests and Ruff only. It does
not run Dashboard typecheck, frontend tests or the production build. This CI
coverage gap is disclosed rather than changing unrelated CI configuration.
The requested feature commit/push/PR and remote CI verification follow this
pre-delivery record; their actual SHA, PR and run results will be reported with
the delivery. No remote CI success is claimed in this pre-commit record.
The independent audit remains CONDITIONAL; operator manual acceptance closes
the local AUD-01 manual gap, independent browser automation stays NOT VERIFIED,
and AUD-02 remains a nonblocking LOW development-overlay limitation under strict
CSP. No merge, auto-merge, deployment or Phase 2 approval is authorized here.


### Dashboard Stage 1G frontend CI amendment (2026-11-12)

Confirmed clean dedicated Dashboard worktree, local/remote/PR #51 HEAD
`b22a6363ef8a86ec6bdc5ea6bb570e2caf78a427`, and unchanged remote main
`426ecc34078d5e10a34bfa29e82ace40cfea15db`. Added a separate Ubuntu 24.04 /
Node.js 24 LTS frontend job with immutable official Action SHAs, clean official
npm registry installation with lifecycle scripts disabled, dependency manifest
hash verification, typecheck, tests, production build and offline source guard.
The original Python job and top-level workflow configuration are unchanged.

Local developer verification passed: YAML parsing and original-job comparison,
script/registry review, typecheck, 10 tests, production build and offline guard.
No local clean-install or actionlint pass is claimed. Only workflow and Dashboard
verification/README/progress documentation change; no application/CSP/lockfile,
credential, financial or trading-safety change is included.

Earlier CI #87 covered only Python/Ruff. New job results are not inferred from
that run or local checks; the refreshed HEAD, run link and both actual job results
will be reported in existing PR #51 after push. This entry is the pre-push record.
The amended workflow requires targeted review before human merge; no independent
acceptance or audit upgrade is claimed. Independent browser automation remains
NOT VERIFIED and the LOW overlay/CSP limitation remains nonblocking. No new PR,
merge, auto-merge, other-worktree or stash operation is authorized/performed here.


#### Stage 1G actual GitHub results

CI #88 (`43361893063`) completed SUCCESS for
`d33e6ecf5999d251c0d2f8cb495eae4be8116878`. Frontend verification passed on
Ubuntu 24.04 / Node v24.22.2: clean locked install (25 packages, scripts disabled),
both manifest hashes unchanged, typecheck, 10 tests, production build and offline
guard. Tests and Ruff also succeeded: 5489 Python tests passed with 2528 warnings;
both Ruff checks passed. Job logs confirm the correct PR temporary merge/base.

This docs-only follow-up records actual remote evidence in Dashboard verification
and README, distinct from prior local checks and Python-only CI #87. It changes no
workflow or application logic. Its refreshed HEAD will receive a repeat CI run;
actual final results are reported on PR #51. Targeted review of the amended
workflow remains mandatory before human merge; no independent acceptance,
browser-automation coverage, merge or auto-merge is claimed.

### SPY live market-data read-only probe V1 implementation (2026-11-19)

Verified GitHub main via the GitHub connector as
`6b13cf0e1b1d72d308cbc4e29a0a2414b8e653e8`; created independent branch
`feature/ibkr-spy-live-readonly-probe-v1` in
`/private/tmp/alphaforge-spy-live-readonly-probe-v1`. Preserved the original
worktree and its unrelated uncommitted progress change.

Added an independent default-offline SPY/Paper/7497 probe, its owner-only launcher,
and synthetic config/native-FakeSocket tests. Reused the pinned official SDK,
owned wire transport/reader/decoder, CallbackBridge capture/bootstrap checks,
lease, terminal and private evidence infrastructure. The closed read-only
allowlist does not inherit BUY authorization. Full observation, strict native
Live type/Bid/Ask correlation, delayed/permission rejection, cancel/close and
fsynced evidence gate the observation label. This label never grants BUY authority
or establishes exchange timestamp/order freshness.

Actual initial verification: `uv sync --locked --offline` succeeded using cached
packages, without dependency/lockfile edits; 49 focused native/FakeSocket tests
passed in 11.47s under the existing socket-denying SDK verifier. Full regression
and independent Astra/high review follow; no result/approval is inferred.
No real Broker test, TWS change, BUY --execute, spending, deployment, push or merge
was performed. New source/tool files change the aggregate protected source digest;
old source/install/deployment approval must not be reused. Owner approval after
code audit remains required for an actual Paper connection. See
`docs/IBKR_SPY_LIVE_READONLY_PROBE_V1.md` for the display-only acceptance command.

#### Probe V1 final verification and independent review (2026-11-19)

Independent Astra/high reviewer completed source inspection and separate synthetic
experiments without editing implementation/tests. The initial blocking finding
was reproduced: pre-request work consumed the promised quote observation window.
The implementation now starts the full window only after reqMktData completes its
owned transport write; the independent 0.4-second-delay reproduction passes.
The reviewer accepted the final scoped software boundary with no unresolved
blocking finding. Full evidence, limitations and exact artifact hashes are in
`IBKR_SPY_LIVE_READONLY_PROBE_AUDIT.md`. This is not Owner network, deployment or
trading approval. The review's independent runs were 100 combined cases, one
additional final-source failure case, two added source-change cases, and 19
configuration/default-entry cases; they are not claimed as a single full run.

Final implementation-side results:

- Focused configuration/default-entry plus native/FakeSocket matrix: **83 passed
  in 17.82s**, comprising 19 configuration tests and 64 native tests. Run through
  the pinned SDK verifier inside macOS `sandbox-exec` with `(deny network*)` and
  a denied synthetic canary, plus the verifier's Python socket-denial audit hook.
- Existing BUY-wire/account/handshake selection with the lifecycle SDK harness:
  **104 passed, 64 skipped in 101.58s**. The account-native fixture name differs
  from that harness; those skipped cases are not counted as passes.
- Correct account/positions SDK verifier, with the OS-denied synthetic canary:
  **99 passed in 21.61s**, no skips. The first attempt lacked the required canary
  environment and stopped at 95 passed/1 failure. A nested sandbox launch was
  denied by the shell sandbox; the explicit deny-network sandbox was then started
  through the reviewed escalation path. No Broker network action was involved.
- Full generic repository suite in isolated Python with a socket-denying audit
  hook: **7308 passed, 744 skipped, 2527 warnings in 202.05s**. Opt-in native cases
  remain skips in this non-SDK run. Collection preceded the final two opt-in
  source-change additions; both were subsequently included in the 83-case native
  focused run. Warnings are the existing exchange_calendars/NumPy deprecations.
- Whole-worktree Ruff check and format check passed (317 Python files);
  `git diff --check` passed. All 12 artifact hashes in the independent review
  table were rechecked against the final worktree and matched.

The first generic full run was **7307 passed, 731 skipped, 1 failed**. The sole
failure, `test_bootstrap_rejects_unsafe_parent_and_duplicate_keys`, was independently
reproduced against the untouched `6b13cf0` baseline. It assumed unsafe temporary
ancestors, which is not true for the default macOS pytest directory. Its synthetic
fixture now explicitly creates a group-writable parent (0770). This changes only
the test, not any bootstrap/runtime policy or BUY risk gate. The final full run
above passes with this portable fixture.

Final protected aggregate source digest, also independently matched:
`d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063`.
Offline `--describe` confirms OFFLINE_NO_NETWORK, broker_connected=false and
execution_authorized=false. This digest identifies the candidate; it is not an
approval. Existing source files and uv.lock are unchanged, but the new source/tool
inventory invalidates historical aggregate-source and installation approval.

Final candidate inventory: new `src/alphaforge/ibkr/live_quote_probe.py`,
`tools/ibkr_spy_live_quote_once.py`, `tests/test_ibkr_live_quote_probe.py`,
`tests/test_ibkr_live_quote_probe_wire.py`,
`docs/IBKR_SPY_LIVE_READONLY_PROBE_V1.md` and
`docs/IBKR_SPY_LIVE_READONLY_PROBE_AUDIT.md`; modified this progress log and the
single existing first-connect synthetic test described above. Candidate changes
remain uncommitted in the dedicated branch/worktree; no push, PR, merge, install
mirror update or deployment occurred. Runtime evidence/test logs remain outside
Git. No credentials or .env were accessed. Zero spending remains authorized.

External acceptance remains blocked pending the Owner's separate approval of the
reviewed source and exact deployment, current manually inspected Paper TWS session,
existing entitlement and the real read-only API observation. No real broker test
was run. FakeSocket verification is not IBKR API acceptance. A successful future
read-only observation still does not establish exchange freshness or BUY authority.

#### Probe V1 GitHub delivery preparation (2026-11-19)

Owner explicitly authorized commit, push and PR creation from the existing branch
and worktree, without squash or merge. Rechecked GitHub main as the unchanged
`6b13cf0e1b1d72d308cbc4e29a0a2414b8e653e8`. Reviewed the complete eight-file
candidate and independent audit, confirmed all 12 reviewed artifact hashes and
protected aggregate source digest match, and verified the observation-window
remediation remains in the final source. Added-content credential-pattern and
account-literal checks passed; account literals are declared synthetic fixtures.
The delivery inventory contains no .env, credentials, private evidence, SDK local
files, test logs, generated data or temporary artifacts.

No implementation or test change was made for delivery. Reused the actual prior
logs: 83 focused passed; 104 affected passed / 64 skipped; 99 account-native
passed; 7308 full passed / 744 skipped / 2527 warnings, with the collection timing
qualification above retained. No full-suite rerun was performed. Whole-worktree
Ruff lint and format checks passed (317 files), and whitespace checks passed.
The independent audit remains scoped technical acceptance, not deployment,
network or BUY authorization. No --observe, Broker connection, trading API,
TWS setting change or Paper BUY permission change occurred.

This entry precedes the authorized commit/push/PR. Their actual identifiers and
GitHub CI state will be reported after remote verification; no CI result is
inferred from local test results. The original pre-delivery uncommitted record
above describes its earlier point in time. Fresh source/deployment review and
separate Owner network approval remain required for real Paper API acceptance.

#### Offline native cash diagnostics candidate (2026-11-21)

Implemented a separate in-memory diagnostic analyzer on baseline
`6304758552ed675e48f466e1dad4dd2b5c478b89` in the dedicated
`fix/paper-buy-cash-evidence` worktree. It validates actual completed summary and
startAPI request bytes, reconstructs the complete retained inbound framing, and
reuses the pinned official quiet SDK decoder to compare all native callback
sources and ordering with retained CallbackBridge captures. It separately reports
missing required cash, USD/account/request/end conflicts and stale receipt times.
No missing amount is filled or replaced. Reports always deny funding,
authentication and execution authority; no CashObservation or grant is produced.

The library opens no evidence path, canonical Slot, database, lease, transport or
client. No CLI or new network profile was added. Existing BUY runtime, financial
policy, approval, reservation, Kill Switch and unknown-send behavior are unchanged.
The development agent used only fictional synthetic records and did not access
real Proposal/Evidence/Slot files, connect to a broker, run an execution launcher,
change TWS settings, send orders or spend money. Historical native evidence work
by the coordinating investigator is separate and is not claimed as this agent's
verification. Missing SettledCash remains an unresolved acquisition blocker;
`DIAGNOSTIC_READY` never means the funds issue is repaired, and the upstream cause
remains `UPSTREAM_INDETERMINATE`.

`IBKR_PAPER_BUY_CASH_DIAGNOSTICS.md` specifies the evidence/provenance boundary and
a minimum proposed future one-shot summary-only read-only investigation. That
plan is not implemented or authorized, does not widen an existing profile, and
cannot retire/rearm the historical BUY Slot or reuse spent consent. Official
account-updates documentation was read on this date; it does not establish an
alternative value equivalent to the required SettledCash observation.

Actual verification used the existing pinned local 1052.1 SDK in isolated Python,
OS `sandbox-exec` network denial and the verifier's Python socket audit denial:

- Initial focused diagnostic matrix: **43 passed in 0.23 seconds**.
- Focused plus affected financial/BUY/native-wire matrix:
  **137 passed in 102.42 seconds**. This ran the initial 43 diagnostic cases plus
  `test_ibkr_paper_buy_financial.py`, `test_ibkr_paper_buy.py` and
  `test_ibkr_paper_buy_wire.py`.
- After final local hardening of complete-ingress callback time, handshake timing
  and outgoing message-ID correspondence, the complete diagnostic file reran:
  **46 passed in 0.23 seconds**. The added cases reject an order message disguised
  by a read-only operation label and forged packet timing. Existing BUY code did
  not change; its prior matrix was not repeated for this isolated delta.
- Ordinary affected CallbackBridge/bootstrap/wire/diagnostics tests ran separately
  without SDK preloading, still with OS and Python socket denial:
  **237 passed in 0.62 seconds**, one existing exchange_calendars/NumPy timedelta
  deprecation warning.

The first attempt to nest `sandbox-exec` inside the managed sandbox was denied by
macOS before tests started. The same bounded synthetic command was then run under
the approved outer tool execution with the explicit deny-network profile; no
network-permitting fallback was used. No full-suite, CI, real-broker success or
independent collaborator acceptance is implied. Independent review is pending.
No commit, push, PR, merge, installation or real deployment was performed.
Final whole-worktree Ruff lint passed; format check reported **324 files already
formatted**. `git diff --check` passed. Only the new analyzer, its synthetic test
file, the new diagnostic contract document and this progress log changed.

#### Coordinating historical cash investigation and baseline verification (2026-11-21)

The coordinating investigator, separately from the synthetic-only development
agent, completed read-only inspection of an in-memory image of the historical
Slot. Schema, journal hash-chain and checkpoint-projection checks passed. Original
private-file hashes and modification times matched the pre-inspection baseline
afterward. No canonical database recovery/lock-write path, broker connection,
execution launcher or Slot modification was used.

The actual retained summary request was **71 bytes**, completed **71/71**, and
matched official `createAccountSummaryRequestProto` plus framing byte for byte:
request ID 9001, group All, and exactly the four required tags including
SettledCash. With negotiated server 226, all **21 inbound frames** reconstructed
(one handshake and 20 application frames), leaving no incomplete frame. Pinned
SDK decoding produced **40 application callbacks**, byte-identical in source,
packet identity and name to the retained application callbacks; only the two
local connect/close notifications were outside this application-stream comparison.

The three raw account-summary values were AvailableFunds, BuyingPower and
TotalCashValue, with matching request/account/USD. No alternative prefix/currency
contained the absent field; no SettledCash bytes appeared anywhere in the retained
inbound stream. The only SummaryEnd was the last application packet. Thus the
retained request/SDK/callback path did not lose SettledCash: the field was already
absent in the retained raw response. Its upstream cause is still indeterminate;
no account-type or TWS-bug conclusion is warranted.

The offline analyzer returned DIAGNOSTIC_READY with REQUIRED_CASH_MISSING,
EVIDENCE_STALE_OR_FUTURE and BROKER_ERROR_OBSERVED. The retained error-callback
codes 2104/2106/2158 were informational notifications, not an established cause of
the missing field. Analysis start/end bindings used the original Slot creation
time and an enclosing interval derived from earliest retained monotonic time and
last callback time. Those forensic bounds are not an exact recovered original
acquisition-start claim and cannot establish current financial freshness.

The coordinator also verified main/PR #78 at baseline
`6304758552ed675e48f466e1dad4dd2b5c478b89`. The post-merge push
[CI run 44895125225](https://github.com/liltonyli/AlphaForge/actions/runs/44895125225)
was completed/success, with both jobs passing. This is baseline CI, not CI for the
uncommitted diagnostic candidate. Independent cash-diagnostics review has started;
no review acceptance or deployment authorization is inferred.

#### Cash diagnostic directed-review expiry correction (2026-11-21)

Independent review found one P2 boundary inconsistency: the diagnostic accepted
an acquisition-start age of exactly sixty seconds, while the existing financial
contract requires strictly less than sixty seconds. This did not grant authority
(the diagnostic properties remained fixed false), but its observation label did
not match the documented financial expiry. The analyzer now uses the same strict
`age < 60` condition. New synthetic cases cover 59.999999, 60 and 60.000001 seconds;
only the first retains CASH_FIELDS_OBSERVED_ONLY and the latter two report stale
receipt evidence.

Actual verification after this correction: the complete pinned-SDK focused file
passed **49 tests in 0.24 seconds**, under OS deny-network and Python socket audit
denial. Whole-worktree Ruff lint passed; Ruff format check reported **324 files
already formatted**. The unchanged BUY runtime and its earlier affected wire
matrix were not rerun for this local diagnostic comparison change. Final directed
review acceptance remains pending; this entry records remediation, not acceptance,
deployment or permission for any real acquisition or order.

##### Cash diagnostics independent review and delivery preparation (2026-11-21)

A separate gpt-6-astra/high thread accepted the final limited offline boundary
after P2 remediation: independent focused 49 passed and independent adversarial
11 passed, under OS/Python network denial. Exact scope and final three artifact
fingerprints are recorded in IBKR_PAPER_BUY_CASH_DIAGNOSTICS_AUDIT.md and were
rechecked by the coordinating agent. This does not authenticate upstream cash
or authorize a real connection. The implementation is independent of Module B;
no cross-PR runtime dependency is introduced. PR/HEAD and candidate CI status
will be recorded in the PR handoff after publication, not inferred from baseline
CI. The actual Slot, lock, configuration, original deployment, primary worktree
edits, Dashboard worktrees and stashes remain preserved.

#### Default-disabled cash read-only entry increment (2026-11-21)

This increment continues the original cash-evidence branch from
`4a667f599cbd925d9c94d735c43d52b277abeff1` / PR #79. The earlier offline-only
implementation and its audit are retained as history; their no-CLI/no-acquisition
statements describe that earlier scope. The new candidate adds an independently
gated, default-disabled runtime and launcher. Earlier technical acceptance does
not cover this increment or authorize a real connection. The current contract
and future Owner-command template are appended to
`IBKR_PAPER_BUY_CASH_DIAGNOSTICS.md`; the coordinator will bind its final concrete
source fingerprint after incremental review.

The entry reuses the existing pinned SDK, owned wire transport/decoder,
OperatorTerminal, LocalClientLease and PrivateEvidence. Only API hello/startApi,
one exact four-tag reqAccountSummary and its corresponding cancellation can be
sent. Official outgoing protobuf bytes, message IDs and the three-frame bound are
checked; no order, automatic-binding, quote, positions, ledger/account-updates,
retry, reconnect or fallback request is available. The actual retained acquisition
is passed to the existing offline analyzer, with exact runtime UTC/monotonic start
and end and separate collection, cancel, transport, cleanup, fields and receipt-age
conclusions. No executable CashObservation, grant or financial authority is added.

Default/describe does not stage/import the broker SDK, use TTY/network, acquire a
lease or write evidence. Explicit observe takes a fresh hidden Paper-account input
and a separately fresh scope-digest phrase. Client/session and evidence destination
are automatic. The fixed independent OS-home CashReadOnlyV1 destination rejects
symlink ancestors and resolved PaperBuyV1 paths; production has no evidence-root,
fake-transport, approval or environment bypass option. All injected approval and
transport replacements exist solely in synthetic test processes.

During design review the coordinator noted that historical BUY may have used a
different TWS API-write setting. The new standalone closed read profile therefore
records UNCHANGED_NOT_READBACK and requires no TWS setting toggle. It neither reads
back nor changes API-write/automatic-binding settings. Exact outgoing frames and
positive client identity, plus attempts to invoke forbidden SDK methods while the
connection is open, verify the software's bounded read-only behavior. All existing
activation gates are untouched. Port/account syntax/callback equality remain
supporting checks rather than independent Paper authentication; the Owner's current
Paper identity and readiness inspection remains an explicit fresh attestation.

Review preparation also hardened cleanup: overall cleanup requires cancel-write
completion and confirmed transport fencing, not just a close flag. Physical-close
failure/unmatched counts, an unjoined reader, queued packet or partial frame prevent
cleanup confirmation and retain the local lease in that process. A synthetic first
close failure followed by a later successful close still preserves the failure and
retains ownership. Constructor failure occurs before any transport is opened.
Cancellation blocked by source/clock/identity failure is reported, never bypassed.
Consent and acquisition KeyboardInterrupt stop without success or retry.

Actual verification used synthetic accounts, amounts and packets only. No real
Broker connection, real Slot/Proposal/Evidence access, historical deployment,
execution launcher, TWS setting change or paid service was used. The real observe
entry was never activated: full-entry tests substitute transport and TTY only in
a test harness, inside both OS deny-network sandbox and Python socket audit denial.

- Final focused matrix: **126 passed in 11.16 seconds**, covering the new
  SDK-independent CLI/config file, full native runtime/entry tests and the existing
  49-case offline diagnostic suite. Ten tests launch a new isolated Python process
  through the actual launcher main chain (source fingerprint, account input, pinned
  SDK staging, private evidence and real run_once), without mocking run_once. They
  cover complete and missing-field acquisition, explicit/default SDK selection,
  consent denial/timeout/interruption, initial account interruption, wrong source,
  missing SDK and a synthetic ancestor alias toward a synthetic historical path.
- Full runtime fault coverage includes short fragmented I/O, informational/fatal
  errors, wrong identity/request/currency, duplicates/negative fields, missing end,
  preloaded/late/out-of-scope packets, partial query/cancel writes, source/clock and
  lease/generation changes, disconnect/physical-close/reader/half-frame/queued-tail
  faults and acquisition interruption. Eight additional cases attempt forbidden
  SDK methods while connected, including placeOrder and reqAutoOpenOrders, and
  verify no forbidden frame reaches FakeSocket.
- Separately, SDK-independent CLI plus existing callback/bootstrap/wire/runtime/
  lease/activation-gate regressions ran without SDK preloading: **351 passed in
  3.76 seconds**, with the existing exchange_calendars/NumPy warning and the
  existing multithreaded-fork test warning. These ordinary CLI checks also run in
  normal CI without a pinned-SDK fixture; they are not all skipped SDK tests.
- Initial new-test iterations exposed two test assumptions about official generated
  names: CancelAccountSummary (not CancelAccountSummaryRequest) and its request's
  `group` field (not groupName). They produced 10 failures / 18 passes, then
  10 failures / 104 passes. The assertions were corrected against official source;
  product query encoding was already correct. A later intermediate matrix passed
  118 tests before the final eight connected-method denial cases were added.
- Final whole-worktree Ruff lint passed; Ruff format check reported **330 files
  already formatted**. `git diff --check` passed. No full repository test, new CI,
  real-broker response or independent final acceptance is claimed here.

Source and tests are frozen for independent incremental review. No commit, push,
PR mutation, merge, installation or deployment was performed by the development
agent. Missing SettledCash's upstream cause remains unresolved. The new entry is
implemented but cannot make the old BUY state reusable or authorize another BUY.

#### Incremental review P3 corrections: exact CLI grammar and I/O wording (2026-11-21)

Independent incremental review identified two P3 issues, with no higher-severity
finding reported for this review round. The first was argparse's default option
abbreviation: `--approve <64-character value>` could be parsed as the source-digest
option, and `--obs` as observe. This did not bypass fresh controlling-terminal
consent or grant execution authority, but it contradicted the documented exact
CLI grammar. The launcher now sets `allow_abbrev=False`. Two new isolated-process
cases verify that both abbreviations reject with exit code 2, before SDK, terminal,
network, lease or evidence access.

The second finding corrected an overbroad description of I/O guards. Source,
lease and UTC/monotonic authorization checks apply to socket creation, connect and
outbound writes. The existing receive path checks lease and monotonic deadline;
it does not invoke the activation's source/UTC guard at every read. Final reporting
rechecks source/binding, and disconnect intentionally remains unconditional with
respect to fresh authorization so failure/expiry cannot block cleanup. The current
design and run_once docstring now state this precisely. No shared transport or
runtime behavior was changed for this wording correction.

Actual targeted verification after remediation: **19 SDK-independent CLI/config
tests passed in 1.81 seconds**, under OS deny-network and Python socket audit
denial, with one existing exchange_calendars/NumPy warning. Ruff lint and format
checks passed for all three touched Python files; `git diff --check` passed. The
prior full native/FakeSocket matrix was not repeated for this parser-only behavior
change and documentation delta. Final independent follow-up acceptance remains
pending; the coordinator will request closure in the same review thread. No real
broker invocation, commit, push, PR change, merge or deployment was performed.

The same independent Astra High thread subsequently closed both P3 findings:
19 targeted tests passed in 1.34 seconds; no unresolved finding remained in the
incremental scope. Its earlier 126-test matrix and ten independent adversarial
cases remain separate actual evidence. Source/test fingerprints are recorded in
`IBKR_PAPER_BUY_CASH_DIAGNOSTICS_AUDIT.md`. The coordinator filled the exact
reviewed source fingerprint into the Owner commands and checked the default
describe command, which reported no Broker connection or authority. The entry is
implemented and software-tested; real cash remains unverified. New PR HEAD/CI
results are recorded in PR #79, never inferred from its previous successful run.

### Bounded Account Updates diagnostic development (2026-11-23 UTC)

Added an explicit `--account-updates` selection to the default-off cash read-only
launcher. The existing summary mode remains the default. The new diagnostic
reuses source-bound controlling-terminal consent, the generated client lease,
pinned SDK, private evidence and physical cleanup; it sends only one exact
single-account subscribe and unsubscribe. The separate unsubscribe write receipt
is never represented as a broker acknowledgment. All four documented account /
portfolio / time / initial-download callbacks and native counterparts are
retained and replayed. No fallback, retry, BUY/Slot operation, TWS change, SDK
upgrade, paid service or real broker request was performed by this development.

The analyzer reports readiness/reset absence or conflict, missing/repeated
completion, callback/account/window conflicts and settlement key/currency,
BASE/segment/ledger variants. Future dates and raw settlement text are not
interpreted or converted to current settled cash. Every result continues to deny
funding, authentication and execution; the actual missing summary SettledCash
remains unresolved. See `IBKR_ACCOUNT_UPDATES_DIAGNOSTIC.md` for the official
basis, interpretation limits and future observation boundary. The coordinating
investigator's separately retained evidence analysis is not claimed as a
synthetic development observation.

Actual final delta verification: **147 passed in 14.40 seconds** using
`tools/verify_ibkr_account_updates.py`, existing SDK 1052.1, Python 3.12.16 and
protobuf 7.36.2. The matrix includes new Account Updates cases, affected cash
analyzer/runner regressions, and actual launcher calls in fresh isolated test
processes. It covers subscribe/unsubscribe exact bytes, partial/missing cleanup,
all account callbacks including portfolio, future-only settlement text,
readiness/end/currency/segment/prefix conflicts, replay tampering, offline default,
new source-bound TTY profile, isolated evidence destination and refused consent.
All broker bytes and accounts were synthetic. OS `sandbox-exec` denied network
and access to the real AlphaForge private-state directory; an independent Python
socket audit hook denied sockets. Temporary leases/evidence were test-only.
The initial attempt to nest sandbox-exec inside the managed sandbox was denied
before execution; the same explicit deny-network/private-state command then ran
through approved outer tool execution. No network-permitting fallback was used.

An independent incremental reviewer found that rejecting a direct inactive
protobuf helper call did not taint the session if its exception was caught. The
helper now uses the existing fail-closed `_deny` semantics, and the final matrix
includes a regression proving no subscribe can follow that caught denial.
Independent final review is still pending; this milestone claims no acceptance.
Whole-checkout Ruff lint passed, Ruff format check reported **346 files already
formatted**, and `git diff --check` passed. No full-suite/CI/broker success is
claimed, and no commit, PR, merge or real deployment was performed. Work is in an
isolated candidate checkout; original user modifications and historical evidence
were not changed.


## Frozen Account Updates diagnostic independently accepted (2026-11-22 America/Los_Angeles)

Local uncommitted candidate `/private/tmp/alphaforge-account-updates-dev` on base
`41330d84414059107dd3b4c1260ade495a7dd09c` is ready only for a separately authorized
bounded diagnostic observation. Source pin:
`f1e82907679e2f5e57dcf88738ef23d08fc864045a73399585c4ba295b142b4c`. Default remains offline and mode-specific source/TTY scope is required.
The existing account input handles identity; no new config or Proposal is needed.

Developer final synthetic matrix: 147 passed in 14.40s. Independent Astra High
final frozen matrix: 147 passed in 14.82s plus 15 independent adversarial cases in
1.41s. The independently reproduced P3 inactive protobuf helper fail-closed issue
was fixed using existing _deny and both regressions passed. No open finding remains
in this incremental software review. Ruff lint/format and diff checks passed.
No full-project audit, full local suite, remote CI or real-run success is claimed.
Both fresh process describe modes report no network/broker/funding/execution
permission and the reviewed source pin. All installed dependency versions match
uv.lock; dependency/config files and fixed SDK are unchanged.

Read-only retained-stream replay independently confirms the exact four-tag request,
three USD response fields and SummaryEnd with missing SettledCash. Original files
retain matching hashes, inode, modification time and permissions. No real BUY Slot,
Broker/TWS/action entry or credential access occurred. Existing source/deployments,
user modifications, worktrees, Dashboard and stashes were preserved.
See candidate docs/IBKR_CASH_OMISSION_REPLAY_20261122.md,
docs/IBKR_ACCOUNT_UPDATES_DIAGNOSTIC.md (filled display-only command), and
docs/IBKR_ACCOUNT_UPDATES_DIAGNOSTIC_AUDIT.md. Previous real-run authority is spent;
new observation is not authorized by this review, and root cause/cash remain unknown.


## Account Updates GitHub delivery preparation (2026-11-22 America/Los_Angeles)

Remote main was fetched and verified as 41330d84414059107dd3b4c1260ade495a7dd09c.
Created independent feature/paper-account-updates-diagnostics from that base.
All eight reviewed production/test/tool files match the independent Astra High
fingerprints; aggregate source remains
`f1e82907679e2f5e57dcf88738ef23d08fc864045a73399585c4ba295b142b4c`.
Only module source, synthetic tests and redacted documentation are selected.
No .env, raw evidence, SDK, Slot, private configuration or temporary artifact is
read or included for delivery. Prior development and independent review records
are retained; no squash/rebase or existing workspace/stash modification is needed.
Pre-commit Ruff/diff checks run for this delivery; existing exact-source local
147-test and independent 147+15-test evidence is reused without a full local suite.
New final-HEAD GitHub CI must be checked after push; no CI result is claimed here.
No real observation, Broker/TWS/BUY/Slot action, deployment or merge is authorized.


## Account Updates retained failure isolated offline (2026-11-22 America/Los_Angeles)

Started a separate repair branch `fix/account-updates-ingress-cleanup` from deployed
merged PR81 commit `bd2ef5ae1748ac4ea4345c5d83fc4136dc873e65`. Preserved existing
workspaces, merged history, prior review artifacts and uncommitted Owner changes.
The previous real observation authorization is spent; no Broker request is made.

Read-only ps/lsof found TWS PID 31646 listening on 7497, no client connection and no
collection Python process. This current snapshot does not prove run-end cleanup.
Original intent/approval/raw/result were selected by profile/source/deployment/
scope/session/time bindings, not modification time. Canonical hashes and original
file SHA256/inode/mtime/mode/size agree before and after read-only inspection.

Fixed-SDK replay under OS/Python network denial confirms 6185 acquired bytes, 120
complete frames including handshake, 119 application frames and only 38 retained
application-frame callback pairs. That retained prefix matches exactly; 81 acquired
application frames have no saved decoder callbacks. Whole-stream replay reproduces
EVIDENCE_REJECTED/NATIVE_EVIDENCE_INVALID via callback_mismatch. No incomplete frame
suffix exists in retained raw bytes; runtime queue/buffer completeness still fails.
Subscribe completed; unsubscribe has no write record; two physical closes succeeded.
missing_tags=[] does not establish fields, and transport_fenced=false does not imply
a still-open socket. The byte queue ceiling was not reached.

Actual FIRST failure remains INDETERMINATE: generic queue rejection lacks subtype,
occupancy and failure timing. Separate Astra High review agrees with that limit.
Astra High development has reproduced a deterministic synthetic burst failure in
the 64-message fail-fast queue (pre-fix 17 passed/1 failed); a bounded backpressure
repair and independent cleanup stages are in progress. No final review acceptance,
repair test success or real behavior validation is claimed at this milestone.
See docs/IBKR_ACCOUNT_UPDATES_RECEIVE_FAILURE.md for redacted evidence and limits.


## Account Updates bounded receive repair independently accepted (2026-11-22 America/Los_Angeles)

Astra High development and a separate Astra High incremental review completed the
frozen eight-file receive/cleanup delta on merged PR81. The 64-message/262144-byte
queue now applies deadline-limited backpressure without dropping native evidence;
one already acquired bounded frame is retained while waiting. Source/session/
deadline checks remain enforced after wakeup. Physical close, Reader join and
residual checks execute independently after failures. Raw/result/CLI separately
report socket_fenced, reader_joined, native_close_seen and residual_ingress;
conservative composite cleanup and existing request/financial permissions remain.

Developer fixed-SDK/FakeSocket verification: 187 affected tests passed/18.27s,
20 bootstrap/1.532s, 30 generic wire/2.356s. Independent frozen verification:
202 passed/18.89s (187 affected+3 I/O ordering+12 independent adversarial),
20 bootstrap/1.427s, 30 generic wire/2.389s. Ruff lint, 349-file format and diff checks
passed. The independent review has no unresolved finding; its reported bootstrap
verifier private-lock compatibility issue was fixed before the frozen execution.
See docs/IBKR_ACCOUNT_UPDATES_RECEIVE_REVIEW.md for the unchanged review and hashes.

All tests used OS/Python network denial. The developer corrected its initial
private-state protection description: its profile denied a different .local/share
path, not the real macOS Application Support root. The final independent runs
denied both roots plus .env/credentials. This protection is not attributed to the
earlier development executions. No private state was used as a test fixture.

Delivery rechecked all eight frozen fingerprints and reused Python 3.12.16,
protobuf 7.36.2 and 40 installed dependency versions matching uv.lock (Windows-only
colorama absent on macOS). New source inventory:
`ae0b910d6e0074485b388b562653b68cb84485222fe9baf29b19281a88df1230`.
No dependency/SDK/lock/deployment changes, spending or real Broker requests.
Historical FIRST remains INDETERMINATE; this synthetic defect repair is not proof
of the historical first fault or successful repaired real behavior. Original
intent/approval/raw/result and merged/audit history remain intact. PR submission
and exact-final-HEAD CI remain pending at this pre-commit milestone; no Merge.

## Paper Functional Acceptance V1 implementation (2026-11-23 UTC)

Developed in an isolated checkout of main `759ffda`, preserving the original
workspace's modified/untracked Owner documents. The explicitly authorized scope
is offline Paper-only software work; no real Broker connection/order, TWS change,
Canonical Slot closure/change, real client lease, spending or merge was performed.

The default-off `paper-functional-acceptance-v1` selector extends the existing
BUY/Risk/Stop/official SDK/SQLite/native-evidence pipeline and canonical successor
workflow. It requires exact SPY conId 756733, one-share BUY LMT/DAY, XNYS RTH,
positive native USD AvailableFunds and TotalCashValue, positive fee reserve,
complete empty positions/open-orders observations, the USD 2,000 ceiling and
fresh exact controlling-TTY approvals. It does not synthesize SettledCash or
amplify capacity using BuyingPower. Functional review/recovery/launcher results
explicitly retain settlement/financing NOT_VERIFIED and strict_contract_pass=false.
The strict default profile's header/review shape, native tags and requirements
remain unchanged. Both paths retain no-retry/no-resend behavior and reservations
for unknown outcomes. An old occupied Slot cannot be bypassed using this profile.

Actual developer verification so far: Python 3.12.16 with `uv sync --locked`;
62 existing pure financial/Slot tests passed; expanded ordinary pytest selection
118 passed / 14 expected pinned-SDK skips; the socket-audit-denying pinned-SDK
functional matrix passed all 46 tests. The actual launcher PTY subprocess matrix
(strict/functional, success/final interruption) passed all 4 tests in 29.26s.
Initial PTY execution was blocked by filesystem sandbox /dev/tty EPERM; the
successful rerun used approved filesystem escalation with socket audit denial,
FakeSocket and synthetic temporary state still enforced. No real-terminal Owner
consent was inferred from the test harness. Synthetic RTH time is substituted for
runtime scenarios; separate tests exercise actual XNYS holidays, early closes,
DST and close boundaries with explicit timestamps. Ruff lint and 354-file format
checks passed including the independent test file. The affected pinned-SDK
wire/presend/workflow regression completed with 158 passed in 194.38s (including
the four PTY cases); eight existing fork-in-threaded-process deprecation warnings
were emitted, with no failure. The expanded inert-launcher selector check passed
separately. NumPy/exchange-calendars deprecation warnings in pure/calendar tests
are also retained rather than represented as clean external runtime evidence.
Independent incremental review remains pending at this milestone.

The candidate source inventory is
`95866b6001c42b69d8c99f3b62db6768ebf9e860d25be17fa276cb5d231fc9f1`.
See docs/IBKR_PAPER_FUNCTIONAL_ACCEPTANCE_V1.md for native-field source semantics,
future separately authorized source-pinned Owner entry, and present blockers.
No actual Broker history originals were supplied; #80's historical interval is
attributed to its existing documentation, not a new private Slot inspection.
Real process/lease eligibility, offline Owner closure and new independent
network/order authorization remain absent. No strict financial contract pass or
real native fill/funding evidence is claimed by these synthetic results.

## Paper Functional Acceptance V1 independent increment verified (2026-11-23 UTC)

The separate Astra incremental review completed without a confirmed blocking
implementation finding. It made no production edits. Its combined run under
macOS OS network denial and process-wide Python socket audit denial passed
103 tests in 102.49s: 53 independent adversarial cases, 46 functional cases and
4 actual-launcher synthetic PTY cases. The final expanded inert-selector test
also passed independently (1 test, 0.06s). Independent coverage includes RTH
closure before the first physical send and after exactly one byte, retained
unknown reservations, no retry, profile/claim tamper rejection, native field
scope/amount errors and unchanged strict behavior. Ruff and diff checks passed.
See docs/IBKR_PAPER_FUNCTIONAL_ACCEPTANCE_AUDIT.md for exact commands, reviewed
file hashes, warning details and bounded review conclusions.

The independently recomputed source inventory remains
`95866b6001c42b69d8c99f3b62db6768ebf9e860d25be17fa276cb5d231fc9f1`.
This acceptance applies only to the reviewed offline software increment.
Actual Broker history originals, real process/lease eligibility, Owner pre-send
closure approval and new independent connection/order authorization remain
unresolved. Settlement and financing remain NOT_VERIFIED; no strict financial
contract pass, live applicability, real fill or actual funding proof is claimed.
No real Canonical Slot or TWS setting was changed, no order was submitted, no
service was purchased and no GitHub merge occurred. Publication and exact-HEAD
CI remain for the parent delivery step.

## Paper Functional Acceptance V1 PR delivery (2026-11-23 UTC)

Published [PR #83](https://github.com/liltonyli/AlphaForge/pull/83) from the
independently audited implementation commit
`1e8f508cbf5b70adaf44c638dcd86b9773da69c5`, based on main `759ffda`.
This delivery record changes documentation only; the reviewed source inventory
and all twelve recorded audit-artifact fingerprints still match. Original
workspace document hashes, modified/untracked status and five stashes were
rechecked unchanged. The isolated implementation checkout was clean at commit.

Remote CI was queued at publication. Exact final-HEAD results are tracked in the
PR body and linked Actions run; no remote success is inferred from local tests.
The PR remains open and unmerged. All real history, closure, deployment and
fresh Broker connection/order authorization blockers above remain unresolved.

## 2026-11-19 — Dashboard V0.2 isolated read-only implementation

- Independently fetched and verified origin/main at
  `025cbb534304ad25c1a4bd7c25b5a8b7da356d65` with `git ls-remote`.
  Created `feature/dashboard-v0.2-readonly-integration` in the separate
  `AlphaForge-dashboard-v0.2` worktree. Existing main/IBKR edits, stale worktree
  registrations and five stashes were inspected by Git metadata only and preserved.
- Added a standard-library backend exclusively under `dashboard/backend`, an explicit
  Owner-selected offline projector, bounded atomic private snapshot publication, strict
  source/display validators, COMPLETE inventory research consumption, fixed loopback GET
  routes and same-origin static frontend serving. Protected source paths were not changed.
- Integrated account/positions, SPY one-shot evidence, data health and research summaries;
  added the fifth Chinese Trading page as a non-executable architectural placeholder.
  Preserved financial unknowns, precision, source statuses and evidence limitations.
- Account public records lack observation timestamps; quote public records omit independent
  contract/type evidence. These limits are explicit. No raw evidence references were opened,
  no real private records were selected, and no Broker connection or execution was attempted.
- First coherent milestone: 55 synthetic backend tests passed and TypeScript checked.
  Expanded verification reached 98 backend tests and 19 frontend tests passing; existing
  research/strategy/account/probe regression selection: 187 passed, 64 skipped (existing
  account tests require the dedicated OS-denial verifier). Detailed final commands/results
  and subsequent changes are retained in `dashboard/VERIFICATION.md`.
- Added a separate Dashboard backend CI job while retaining existing frontend checks.
  Remote CI was not run; no push, PR or merge occurred.
- External blocker: browser-control host unavailable, so interactive desktop/mobile visual
  QA could not be performed. SSR, theme/navigation static regression and real loopback HTTP
  checks are not substitutes for browser acceptance. Independent Astra High review is pending.

### Dashboard V0.2 final self-review follow-up

- Cleared the retained first-read snapshot on every failed second read, with changing-file
  and disappearing-file regressions; private source byte hashes remain disk-only.
- Added explicit rejection tests for contradictory/unsupported quote contract and market-type
  fields. Final focused backend suite: 102 passed; frontend suite: 19 passed.
- The release/real-data operational decision remains NO-GO pending independent Astra High
  acceptance and browser QA. The branch is ready for independent offline audit; real-data
  integration is NOT VERIFIED. No collaborator approval or existing BUY authorization
  validity is inferred from the unchanged protected digests.

## 2026-11-23 — Dashboard V0.2 targeted audit remediation

- Verified the exact audited parent `eee6baca8e4be0e354c42c4ad132c31a7aaae596`,
  original base ancestry, correct V0.2 feature branch/worktree and initially clean state.
  Preserved the original implementation and independent NO-GO audit history.
- Reproduced all four AF-AUD-01 failures before modifying production code: each rehashed
  malformed/contradictory publication was incorrectly accepted and its rejection test failed.
  Added strict existing-publication schemas and cross-file source, strategy, provenance,
  metrics, ledger/CSV and declared-benchmark consistency checks without importing the
  research engine into the service or creating new financial metrics. Synthetic source
  classification is bound to the current producer contract, not a human-readable label.
- AF-AUD-02: recheck the consumed directory descriptor and safely reopened configured path;
  replaced, missing and symlink directories clear results. AF-AUD-03: a two-second absolute
  socket deadline ends slow requests, with one synchronous handler and one joined watchdog.
  No unbounded workers/queues, outbound connections or framework dependencies were added.
- Final verification: semantic-integrity suite 63 passed; complete backend 172 passed;
  frontend 19 passed; typecheck/build, Ruff, source guards and Git whitespace checks passed.
  Affected core regression: 187 passed, 64 skipped, 0 deselected. Skips still require the
  specialized pinned-SDK/OS-denial fixture harness and are not passes.
- Verification history includes the four intentional original red tests and one subsequent
  TCP-close assertion failure (macOS reset versus EOF), corrected in the test without
  changing server behavior. Detailed commands/results and audit dispositions are in
  `dashboard/VERIFICATION.md` and `dashboard/docs/AUDIT_REMEDIATION.md`.
- All 147 protected files and existing digest algorithms remain unchanged from the audited
  parent and original base. No protected source, dependency lock, risk/execution module,
  existing other worktree or stash was changed. No private evidence, Broker connection,
  account access, real-source import/export, order, paid service, push, PR or merge occurred.
- Browser-control retry still reports "The browser access host is unavailable". Browser
  interaction/mobile/refresh/disconnect acceptance and real-data integration remain NOT
  VERIFIED. Sustained local floods and OS-stalled disk I/O are not availability guarantees.
- The local remediation is prepared for a focused commit on the same branch and targeted
  independent re-review. This implementation milestone does not claim reviewer approval
  or reverse the prior release NO-GO; browser acceptance remains outstanding.

## 2026-11-23 — AF-AUD-01 final targeted development remediation

- Verified a clean V0.2 worktree on feature/dashboard-v0.2-readonly-integration
  at exact HEAD 34ab52839e8681b9df9f7a3aeaf83acc4831f2f5 before changes.
- Reproduced all five independent cases on unchanged source. Four contradictions
  returned AVAILABLE with one run each. The valid producer Decimal parameter
  0E-1000 returned ERROR with no runs. The permanent red-test run recorded
  0 passed, 5 failed, 0 skipped, 63 deselected.
- Corrected full benchmark-session equality, terminal order-event cardinality,
  schema validation of both duplicated parameter/specification copies, and
  the evaluation-defined share-quantity identity for open-position episodes,
  including split-before-trade ordering and dividend quantity neutrality.
  Internal model Decimal parameters retain exact strings under bounded parsing;
  public financial Decimal checks remain unchanged. No performance replay was added.
- Focused research/publication verification of the candidate recorded 112 passed,
  0 failed, 0 skipped, 0 deselected. The strengthened held-split selection recorded
  4 passed, 0 failed, 0 skipped, 92 deselected. Final actual-worktree Dashboard backend
  regression recorded 205 passed, 0 failed, 0 skipped, 0 deselected, including all
  existing directory identity and HTTP deadline/recovery cases.
- Frontend verification from identical tracked source recorded 19 passed, 0 failed,
  0 skipped, 0 deselected. Production/test TypeScript checks and production Vite build
  passed. The default Vite configuration bundler initially encountered a sandbox
  write denial through the node_modules symlink. The native config loader built
  successfully with all outputs in the temporary copy. Ruff lint, format and Git
  whitespace checks passed. Static offline/API-client guards passed.
- All 147 protected files match the original feature base
  025cbb534304ad25c1a4bd7c25b5a8b7da356d65, the protected manifest and the worktree.
  Buy/Probe digest d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063
  and Account digest 0a3b5a56c7f279abfde444c0479c37410fa1ba8d80cd0e3d57999ee42a9387da
  remain unchanged. No protected modules or dependency locks were modified.
- Automatic approval review initially rejected worktree writes under the prior
  audit's read-only instruction. The user explicitly authorized this development
  thread's two source/test files, necessary audit documentation, progress notes
  and one local commit in chat. Independent audit threads remain read-only.
- This is implementation verification, not independent acceptance. AF-AUD-01 awaits
  independent re-review of the local remediation increment. AF-AUD-02/03 production
  files were untouched. Browser acceptance remains outstanding and real IBKR data
  integration remains NOT VERIFIED. No private evidence, credentials, Broker access,
  orders, paid service, push, PR, rebase or merge occurred.

## 2026-11-23 — AF-AUD-01 narrow producer-contract remediation

- Verified clean V0.2 branch `feature/dashboard-v0.2-readonly-integration` at
  `eec7f29f89d0164083289c46aaca171afb3ee4c1`, whose sole parent is
  `34ab52839e8681b9df9f7a3aeaf83acc4831f2f5`.
- Reproduced both reviewed defects on that revision with actual synthetic producer
  outputs. The first run recorded 3 passed, 4 failed, 0 skipped, 96 deselected,
  including two test assertions that incorrectly required the benchmark to hold
  shares at the split. Removing that assumption produced 3 passed, 4 failed,
  0 skipped, 96 deselected. All four failures in the corrected run were expected
  product behavior mismatches, including contradictions in a zero-held benchmark.
- Reused internal bounded Decimal parsing for the three regime thresholds.
  Validated split declarations against accumulated quantities in strategy and
  benchmark records, including applied ratio, integer divisibility, and share bounds.
- Focused synthetic verification recorded 42 passed, 0 failed, 0 skipped,
  67 deselected, including all five earlier cases and a completed episode with
  two held splits. The actual worktree's full Dashboard backend suite recorded
  218 passed, 0 failed, 0 skipped, 0 deselected.
- Frontend tests from the tracked source copy recorded 19 passed, 0 failed,
  0 skipped, 0 deselected. TypeScript production and test checks, Vite build
  with the native config loader, Ruff lint and format, offline source guards,
  and Git whitespace verification passed.
- Independently compared 147 protected files against the original feature base
  `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`. Buy/Probe digest
  `d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063` and
  Account digest
  `0a3b5a56c7f279abfde444c0479c37410fa1ba8d80cd0e3d57999ee42a9387da` matched
  the published inventory. See `dashboard/docs/AUDIT_REMEDIATION.md` for the
  targeted review handoff. Independent re-review and browser acceptance are pending.
  Real IBKR data integration is NOT VERIFIED.

## 2026-11-23 — AF-AUD-01 regime ranges and action schedule uniqueness

- Verified a clean V0.2 worktree on `feature/dashboard-v0.2-readonly-integration`
  at `c1a7716713c20086ead4859dad0397cf9bedd996`, with parent
  `eec7f29f89d0164083289c46aaca171afb3ee4c1`.
- Replayed the prior review's range and duplicate-split fixtures before editing.
  The original HEAD recorded 3 passed, 7 failed, 0 skipped, 6 deselected.
  All seven failures reproduced the reviewed contract violations.
- Added exact Decimal comparisons for the three regime thresholds and action
  schedule checks for unique event IDs and unique kind, symbol, and session keys.
  Existing parsing limits and original serialized values are preserved.
- The prior review fixtures recorded 16 passed, 0 failed, 0 skipped, 0 deselected
  against the candidate. Focused publication checks recorded 54 passed, 0 failed,
  0 skipped, 67 deselected. The selection included the prior five regressions,
  valid signed and exponent zeros, correct and contradictory split quantities,
  valid same-session different-kind actions, and optional benchmark states.
- The actual V0.2 worktree's Dashboard backend suite recorded 230 passed, 0 failed,
  0 skipped, 0 deselected, including existing directory identity and HTTP cases.
  Frontend recorded 19 passed, 0 failed, 0 skipped, 0 deselected. The TypeScript
  checks, Vite build with the native config loader, Dashboard Ruff lint and
  format, and offline source guard passed.
- Independently compared 147 protected files to the original feature base
  `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`. Buy/Probe digest
  `d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063`
  and Account digest
  `0a3b5a56c7f279abfde444c0479c37410fa1ba8d80cd0e3d57999ee42a9387da`
  matched the existing inventory. Independent acceptance and browser acceptance
  remain pending. Real IBKR data integration remains NOT VERIFIED.

## Dashboard V0.2 research scope reduction (2026-11-24)

Removed the Dashboard research reader, publication validator and source selection
from the delivery after the review of `3aa92d3401d5e13494b1cca100bab8fed5e0943a`.
AF-AUD-01 remains OPEN for full Research. Its code and tests remain in that parent.
The research GET always returns UNAVAILABLE and an empty list. Health reports the
same status. The five Chinese pages retain the account, positions, SPY quote,
health and read-only Trading views. Strategies explains the V0.2 exclusion.

Local verification passed 100 backend and 19 frontend tests with zero failures,
skips or deselections. Typechecks, build, Ruff and offline guards passed.
The 147 protected files matched the feature base. AF-AUD-02/03 retain their
original directory identity and HTTP scope. Independent reduced-scope review and
browser acceptance are pending. Real IBKR data integration is NOT VERIFIED.
See [verification](../dashboard/VERIFICATION.md) and the
[independent audit handoff](../dashboard/docs/AUDIT_HANDOFF.md).

## Dashboard V0.2 timestamp precision (2026-11-24)

Reproduced the 30.000001-second Portfolio failure on
`32f43baaaf486e4dd353f563395afcc28a5f935b`. The reviewed frontend now checks
the response's exact UTC microsecond chronology and quote freshness. A legitimate
STALE quote preserves NetLiquidation and the MSFT holding; contradictory data
still clears the bundle. The backend and data provider required no changes.
Verified 100 backend, 21 frontend and 6 headless Chrome tests, all passing with
zero skips or deselections. Typecheck, build, offline guards, Ruff and all 147
protected source hashes passed. See the [boundary matrix and independent
re-review steps](../dashboard/VERIFICATION.md). Real IBKR remains NOT VERIFIED.

## Dashboard V0.2 USD display polish (2026-11-24)

Account balances, SPY bid and ask, and position average costs display grouped
USD amounts with two fractional digits. Integer arithmetic rounds ties away
from zero and marks amounts whose numeric value changed. A keyboard-accessible
disclosure exposes each source string as selectable text, including distinct
bid and ask values that round to the same amount. A nonzero negative sub-cent
amount can display as approximately -0.00. Exact zero displays as 0.00.

Frontend verification passed 25 tests, including rounding, source precision,
and responsive CSS regressions. TypeScript checks and the Vite production
build passed. Six production browser checks passed against a synthetic
loopback snapshot at 1440, 390, and 320 pixels. They covered keyboard and touch
disclosure, equal rounded quotes, and wrapping a 128-character source value
inside the holdings table. The Dashboard backend regression passed 100 tests
with 13 upstream deprecation warnings after the loopback bind was permitted.
Offline source and lock guards, Git whitespace checks, and all 147 protected
source inventory entries passed. Real IBKR data integration remains unverified.

## Dashboard V0.2 pinned-main local integration (2026-11-24)

Fetched and verified main `f49f53b8baff704a7cba732a1c14200580175ed7`, unchanged
from the previously observed target. Locally merged it into the audited Dashboard
HEAD `27174ead11d94f105dab83f016a1b0970ef54c40`, retaining all prior history.
Only this progress document conflicted; main's entire text and every Dashboard
insertion were preserved. No financial-core conflict or feature-side protected
source change occurred. Main contributes 14 added and 7 modified protected files,
zero deletions; all 161 current files exactly match its pinned tree.

Historical 147-file manifests remain unchanged. The guard now separates historical
Git-blob/hash evidence from pinned-current-main working/index comparisons and
executes no financial-core functions. Eight synthetic Git regressions cover its
boundaries. Full Dashboard backend: 108 passed, 13 upstream deprecation warnings;
frontend: 25 passed; no failures or skips in final runs. Typechecks, production
build, offline guards, repository Ruff lint/format and whitespace checks passed.
The first backend attempt had 33 sandbox loopback-bind setup errors; permitted
reruns passed. Runtime Dashboard sources, USD formatting and exact disclosures
remain unchanged. Research remains UNAVAILABLE; Trading remains read-only.

GO for local PR preparation against this pinned main. Full repository CI remains
pending future GitHub delivery. No push/PR/GitHub merge, real Broker/private-state
access, orders or spending occurred. This integration does not add execution or
deployment approval. See [integration evidence](../dashboard/docs/MAIN_INTEGRATION.md)
for exact commands, inventory delta, reconciliation rationale and remaining limits.

## 2026-11-24 — Dashboard V0.2 protected guard and CI remediation

Reproduced the integration guard false pass at the audited merge in a disposable
copy. Committed HEAD differed on 21 protected paths while the index and worktree
matched pinned main. The revised guard rejected that same HEAD. It independently
checks the Git trees, index and working bytes, disables Git object replacement,
and preserves both historical manifests. The Dashboard backend CI checkout now
fetches full history. A local depth-one checkout failed on the missing historical
base and a full-history checkout passed all 147 historical and 161 current entries.

The focused guard suite passed 23 tests. The full Dashboard backend passed 123
tests including those 23, with 13 upstream warnings after loopback binding was
permitted. Offline guards, Ruff lint, the 380-file format check and Git whitespace
checks passed. The frontend inputs were unchanged. Independent acceptance and
hosted CI remain pending. See the [verification and handoff](../dashboard/docs/MAIN_INTEGRATION.md#protected-guard-remediation-and-independent-review-handoff-2026-11-24).

## 2026-11-24 — Dashboard V0.2 worktree path identity

Reproduced the incorrect path spellings and omitted Python-named directory on
a case-insensitive macOS volume. The guard now takes every protected path
component from an enumerated directory entry and rejects directories at
protected file paths. The 40 guard regressions and 100 other Dashboard backend
tests passed, including the 33 HTTP tests rerun with loopback bind permission.
Historical evidence, the 161-file pinned inventory, the 21-path negative
control, full and detached PR checkout fixtures, offline guards, Ruff and Git
whitespace checks passed. Hosted Linux CI and independent acceptance are pending.
See the [worktree path verification record](../dashboard/docs/MAIN_INTEGRATION.md#worktree-path-identity-remediation-2026-11-24).

## 2026-11-24 — IBKR Paper SELL V1.0 offline delivery

Verified the remote main at `c6d6304d322a08a78b0dcad82cfc59f1bf0c5ab6` and developed on an independent worktree. The fixed-scope SELL issuer joins the original Flex TCF to a preserved successor copy and requires a fresh native Paper account/position/order acquisition plus separate Owner terminal approval. Durable admission sources, one-share claim, declaration, per-write source/Stop/clock checks, native evidence and fenced recovery have synthetic coverage.

Independent Astra High review found and rechecked kernel pending-input handling during short writes, historical time/pin validation, cross-stream execution/status price checks, crash evidence retention and concurrent recovery inspection. The final independent focused suite passed 85 tests. The 165-file protected source digest is `2da0034e95181ce73ecdc87db3b86f7c2c00a1024dee352b00da2246a70ff4ad`. The Owner runbook, review disposition and reproducible source inventory are in [SELL V1](IBKR_PAPER_SELL_V1.md), [independent audit](IBKR_PAPER_SELL_AUDIT.md) and [source inventory](IBKR_PAPER_SELL_SOURCE.json).

Operational decision remains NO-GO. Development used synthetic Broker peers and private temporary state. The historical BUY successor remains POTENTIALLY_SENT / UNKNOWN with its original cash and fee holds. Real Broker connectivity, ordering, cancellation, release and merge require separate Owner authority.

## 2026-11-24 — Single-Mac Paper SELL V1.2

Developed against GitHub main at b0f2389499cc81060a76641310d3cec05d779671.
The controlled local recovery verifies the complete legacy failure and retains
old evidence and fees. Terminal closure transfers a single share in place.
The new identity runs through SELL acquisition, Risk, TTY approval, journal and
physical write fencing. A socket-denied synthetic launcher test with a real
controlling PTY reached a single simulated fill. Separate synthetic process
exits exercised enrollment, closure, claim and declaration. The accepted
rollback risks and future Owner procedure are in [the runbook](IBKR_PAPER_SELL_V12.md).

Independent Astra High audit and directed fixes completed for the V1.2
implementation at 13f61d1. The reviewer approved PR handoff after independent
wire replay, source inventory comparison and synthetic duplicate-entry checks.
Development's seven socket-denied SDK suites passed 316 cases with a controlling
PTY. See the [audit disposition](IBKR_PAPER_SELL_V12.md#independent-audit).

## 2026-11-27 — First Paper SELL post-fill correlation

Socket-denied replay against the original SDK identified the first rejected
OpenOrder callback and separated the retained order echoes and flat position
from execution and fee evidence. The new read-only verifier checks the pinned
journal, enrollment, approved write and detached Flex confirmation. The
original evidence returned AWAITING_CONFIRMATION and CONFLICT. All 23 focused
synthetic cases passed, including a complete synthetic failure-to-match case.
The [forensic findings and confirmation procedure](IBKR_PAPER_SELL_POSTFILL.md)
describe the outstanding original SELL TCF and the register design.

## 2026-11-27 — SDK 1052.1 Paper SELL native callback compatibility

The socket-denied receiver replay consumed the five retained post-send packets
from the first SELL in their original order. The two coalesced OpenOrder and
OrderStatus pairs and the subsequent flat Position produced all ten expected SDK
callbacks. The archived 308-byte OpenOrder carries passive broker fields absent
from the PR #89 request-shaped synthetic echo. The receiver validates both
representations, including native field presence and the full SDK projection.
The original consumed journal was opened read-only and its bytes matched after
the in-memory check. The historical local CONFLICT and detached TCF correlation
remain separate evidence.

Synthetic end-to-end tests exercise both echoes, fragmented and delayed reads,
wire-to-callback substitution, native journal replay, missing executions and
missing fees. The verified flat advisory with pending acknowledgments and no
execution leaves the simulated SELL at DECLARED / POTENTIALLY_SENT / UNKNOWN,
with reservations held and retry disabled. This change adds no issuer or new
enrollment. Reusing a consumed attempt remains prohibited.

Independent Astra High review of `020e300` identified two evidence conflicts.
A second otherwise valid OpenOrder could change broker metadata and still fold
as a duplicate. A compatible flat advisory could also mask an ordinary position
decrease unsupported by executions. The receiver and journal replay now compare
the complete presence-preserving duplicate order source. Ordinary position
discrepancies keep their original conflict behavior in either arrival order.
The 121 focused socket-denied SDK tests passed after these changes, including
the historical failure-to-detached-match regression. The five archived packets
also passed the receiver and in-memory native replay again.

## 2026-11-27 — Reusable IBKR Paper execution V1, synthetic acceptance

Developed on an independent worktree from bd426810eb32540c80368fc09a4f0c817822c1aa.
The reusable register serializes one fresh Owner-reviewed SPY order across SDK
acquisition, reservation, declaration, native reconciliation and archive. The
synthetic BUY → SELL → BUY sequence reopened one register three times. Unknown
transmission holds the account register frozen. The detached historical post-fill
verifier has no admission path. See the [module and recovery guide](IBKR_REUSABLE_PAPER_EXECUTION_V1.md).

Independent Astra High review found the BUY sampling-order error, SELL share-hold
type mismatch, allocation crash window, fractional-cent accumulation, unread
ingress at the observation cutoff and source recheck after connection consent.
The directed fixes also identify native receipts as SYNTHETIC, check prior archive
pins before physical writes and bind the guarantee to one enrolled simulation.
The original PTY harness could block at waitpid. The corrected harness drains
the terminal until a bounded child exit. On 85a0d8f6688eb9416fe963c08beebb61fafb2480
the independent reviewer ran all 31 reusable tests with the official SDK 1052.1
under macOS network denial and the Python socket audit hook, including the
controlling PTY. All passed in 7.37 seconds with five fork/forkpty warnings.
Development's five-file SDK run passed 218 cases including those 31.
The independently recomputed 174-file protected SHA-256 is
`6ad026b838f05fe9a2bdc4233fa9f7f3d66259c6427b3968c20ecc3d936cf985`.

Independent disposition permits offline PR handoff. Real Paper transport,
canonical operational enrollment, historical obligations, deployment and each
connection and order require separate review and Owner authority. SettledCash
and financing remain unverified. No real connection, transmission, production
journal access, reservation release or merge occurred during development.

## 2026-11-27 — Reusable IBKR Paper operational admission V1.1

Built from #91 merge fa0aca7086e7108b94935412e561204fdc3ec1c6 in an independent worktree. The fixed-path register joins the canonical BUY and SELL journals, two original Flex confirmations and the enrollment receipt. Separate local watermarks fence parallel enrollment and partial rollback. New orders consume one non-revolving budget and explicitly separate the old sold lot from a newly acquired share. Real Paper loopback transport has a distinct foreground TTY gate and fails closed after uncertain evidence or transmission. The historical credentials-free local readback identified the original retained principal and fees. Deployment custody pins and a new runtime authorization remain the Owner's responsibility.

Separate Astra High review approved the offline PR and conditional future one-share Paper Functional Acceptance on 181e933c4df08de7b8750c3ecc0ee356835d4a57. Its independent 22-case socket-denied SDK run passed with one Python forkpty warning. The protected inventory guard verified 177 files against the new fixed digest and all preceding baselines. The [operational guide and audit disposition](IBKR_PAPER_OPERATIONAL_V11.md) describe the per-order approvals, financial limits, failure handling and residual Single-Mac risks. Development performed no production enrollment, connection or order.

The final development regression on the reviewed code passed 509 tests in 278.23 seconds with 41 warnings in the macOS fork/PTY and dependency test paths. Eleven suites covered operational and reusable execution, sell post-fill, native callbacks, wire, recovery, first BUY and presend history under OS network denial and the Python socket audit hook. Ruff lint, formatting and the Git whitespace check passed.

## 2026-11-27 — One-shot non-binding Paper active order observation

Baseline `c712224ccb2f5717526861909b44f45985585dff`. The isolated foreground
entry is `tools/ibkr_active_orders_once.py`. With no arguments it describes the
disabled transport and the protected source fingerprint. A future invocation
requires separate Owner authorization, the audited fingerprint, an explicit
nonzero client ID, an exact Paper account entered on the controlling terminal,
a confirmed Paper TWS login on 127.0.0.1 port 7497 and fresh scope-bound consent.
The observer can enforce its own outgoing allowlist with the native Read-Only
API setting off. Paper identity relies on the Owner's inspection and the exact
singleton managedAccounts reply. The endpoint alone cannot authenticate TWS.

The pinned 1052.1 EClient documents that reqAllOpenOrders takes no arguments,
returns visible orders across clients and TWS, and establishes no association.
The SDK returns openOrder(orderId, contract, order, orderState), orderStatus
(including clientId and permId), and openOrderEnd() without a request ID.
The existing SDK negotiation, FramedConnection, reader, queue, decoder,
write receipts and local client lease are reused. Server versions 219–226
and canonical protobuf callbacks are supported. The ordered bytes permitted
are the API hello for v100..226, 271 with only the approved client ID, then
one 216 with an empty body. Local disconnect emits no frame. Only the three
informational farm notices 2104, 2106 and 2158 for ID −1 are accepted.
SIGINT, SIGTERM, SIGHUP, time limits, source or identity failures, ambiguous
identity, unknown messages, incomplete pairs, conflicting duplicates, missing
end and acquired residual ingress reject completion. There is no retry.

The count includes unique positive permanent IDs with matching account,
client/order ID, active state, parent and exact quantities. Snapshots lacking
the required protobuf field presence, a paired status or unambiguous order IDs
can be refused, including manual orders and other-client activity. Identical
duplicates can arrive in either order. The API provides no causal request ID.
A successful end bounds one locally observed reply. Manual orders, other clients
and accounts, and changes around the snapshot limit coverage. Zero reports
`OBSERVED_ACTIVE_ORDERS = 0` and `ACCOUNT_WIDE_ORDER_COVERAGE = UNVERIFIED`.
Admission still requires independent account, position, funds, historical
obligation and external-client checks. The result is an in-memory count and
scope limitations. No register, enrollment, journal or reservation is opened.
The protected source inventory includes new files. Existing source approvals
are never migrated to this checkout.

Verification used the existing isolated Python 3.12.16, SDK 1052.1 with its
235-file manifest, protobuf 7.36.2, synthetic FakeSocket, macOS deny-network
sandbox and a Python socket audit denial. The focused observer and selected
existing boundary regressions produced 240 passes and 11 fixture-specific
skips. All 20 legacy-deactivation cases passed under their dedicated verifier,
including those 11. Ruff checks covered changed Python files. Real broker
connection remains unauthorized. Paper execution and operational enrollment
remain NO-GO.

Independent Astra High review of `0bad355` ran all 53 focused cases and found
three gaps. A nonempty read racing close could exceed the 2048-record trace
budget without latching its failure. Explicit completion, rejection, fill
and allocation fields could contradict the active order projection. A first
SIGTERM during cleanup could interrupt descriptor closure and reader join.

The observer now latches receive failures through shutdown, allows bounded
in-flight reads to finish, and validates explicit order completion, rejection,
allocation and fill evidence. The foreground signal handler records Stop during
wire I/O and teardown. The observer checks Stop before physical operations,
while waiting and after close. Terminal waits remain interruptible. Regressions
cover the actual trace limit and a first SIGTERM inside local disconnect.
Post-fix focused and selected boundary regressions passed 242 cases under
the same offline verifier. The dedicated 20-case legacy suite passed separately.

Re-review of `a03398e` passed all 64 focused cases and six independent
counterexamples. A seventh counterexample delivered SIGTERM while the CLI
restored its signal handlers and observed publication despite Stop. The final
normal-exit check now follows restoration of every handler. The new end-to-end
case requires clean closure and no output. The updated focused and selected
regression run passed 243 cases under OS and Python network denial.

### PR #93 protected inventory verification

CI #183's Dashboard failure reproduced at `473adf1`. The operational
inventory now verifies the 177 protected files at PR #92 merge `c712224`
against the existing operational changes, modes and SHA-256 digest.
The observer layer admits exactly two additions, each pinned to its
reviewed SHA-256 and mode `100644`, and checks the resulting 179 files
and historical audit records against HEAD, the index and the worktree.

The focused suite passed 55 cases, including the original CI failure
and negative tests for content, mode, deletion, extra source, historical
evidence and index-only or worktree-only changes. All 154 Dashboard backend
tests passed with loopback enabled. Repository-wide Ruff lint and format,
Git whitespace, protected inventory and Dashboard offline checks passed.
Independent Astra High review returned GO after verifying historical digests
and comparing the observer pins with the original audited Git blobs.

### T0 observer refusal diagnostics

The single-run CLI reports fixed categories on refusal. The first known refusal
retains its phase, local query write receipt, dispatch context, actual and
expected callback categories, and error-call shape. A subsequent cleanup fault
is reported separately. An unrecognized callback becomes OTHER. The CLI never
renders exception text, callback arguments or wire bytes in the diagnostic.
A complete receipt describes the local write only. The categories cannot
recover the cause of a previous run or prove remote receipt.

Offline SDK 1052.1 and Synthetic Peer verification passed 180 observer,
bootstrap and lease cases with OS and Python network denial. The suite covered
normal paired dispatch, malformed protobuf, a four-argument error in the
expected classic slot, partial writes, swallowed lifecycle refusal and
secondary cleanup failures. The protected source guard retains the original
PR #93 file pins at merge a78ee53 and admits the reviewed replacement bytes
and modes of the observer and launcher only. Broker access was not authorized.
Paper execution and operational enrollment remain NO-GO.

### T0 local SDK error branch and cleanup categories

The refusal diagnostic uses the numeric code of a four-argument local SDK error
to distinguish NOT_CONNECTED and FAIL_SEND_OORDER. Unknown or non-integer
codes become OTHER. The SDK message and payload are never rendered. After a
failed close, the diagnostic reports the distinct cleanup facts in a stable
order while retaining the first refusal and its query write state.

All 88 observer tests passed with pinned SDK 1052.1 and Synthetic Peer under
macOS and Python network denial. With zero query writes, a connected peer with
partial ingress produced FAIL_SEND_OORDER plus RESIDUAL_INGRESS. EOF with
partial ingress produced NOT_CONNECTED plus RESIDUAL_INGRESS. Independently
failing the socket fence produced NOT_CONNECTED plus CLOSE_CALLBACK and
SOCKET_FENCE, and retained the client lease. These are synthetic results.
The cause of the earlier Paper refusal remains unknown.

### T0 observer cleanup attribution

Five synthetic cases failed at `5263a85`. A repeated physical close failure
lost SOCKET_FENCE after the independent fence succeeded. A raised first reader
join became OTHER, and a timed-out first join disappeared after the final join.
An independent SDK disconnect exception lost OTHER alongside a reader timeout
or when the SDK translated a physical close exception.

The observer now records each failed stage as it happens. Final socket,
reader, callback and ingress checks supplement those facts. An exception that
propagates from a classified operation keeps its original type. The three
required cases retain the first NOT_CONNECTED refusal, with zero query writes
and no published count. Their complete cleanup categories are respectively
CLOSE_CALLBACK,RESIDUAL_INGRESS,SOCKET_FENCE, then READER, then OTHER,READER.
The stuck reader retains its lease. The two confirmed fences release theirs.
A separate case checks that failure to confirm reader exit at lease release
also retains the lease and the existing refusal and cleanup categories.

With SDK 1052.1, Synthetic Peer and macOS and Python network denial, all
94 observer cases, four prior independent counterexamples and 131 bootstrap,
lease, wire and I/O ordering regressions passed. All 62 protected guard tests
passed. The new inventory layer pins only the observer after checking the
original category pins at `5263a85`.
Real broker connection remains unauthorized. Paper execution and operational
enrollment remain NO-GO.

Independent Astra High re-review of `c45ba83` confirmed the three original
counterexamples and returned AUDIT NO-GO. When the final lease probe reported
a live reader after a successful join, the CLI retained the lease and still
published the count. With an earlier SDK refusal it omitted READER.

The observer now makes its final socket and reader checks before selecting the
refusal or constructing the count. Either unconfirmed fence retains the lease
and blocks publication. If both checks fail, both categories are attached to
the first refusal. The protected inventory verifies the `c45ba83` pins before
checking this observer revision.

Under the same two network denials, 102 observer cases, eight independent
cases and 131 affected regressions passed. Eight CLI cases cover both query
outcomes against all four final fence combinations. Only a completed query
with both fences confirmed exited zero and published the synthetic count.
Every final fence failure exited one with empty stdout and retained the lease.
The run emitted nine Python fork deprecation warnings. All 63 protected
guard cases passed, as did repository-wide Ruff lint and formatting.

### 2026-11-28 — T0 observer query admission during inbound processing

On the PR #95 baseline (`7be8fe2`), the foreground could find the packet queue
empty after `managedAccounts` and `nextValidId` while the reader held part of a
subsequent frame, or had extracted it and had yet to publish it to the queue.
Both schedules reproduced a premature SDK query invocation with an admissible
synthetic farm notice. The physical gate refused the request before its write
began. In SDK 1052.1 the protobuf method maps exceptions during serialization
or sending to local error 516. The split 2106 notice reproduced `QUERY_SEND`,
`NOT_STARTED`, `SDK_LOCAL_ERROR`, `FAIL_SEND_OORDER` and failed cleanup with
`RESIDUAL_INGRESS`. The cleanup category records ingress retained at teardown.
The bytes, scheduling and order count of the earlier Paper session remain unknown.

The foreground now holds the transport's existing I/O fence from the final
ingress check through the single SDK invocation. When the reader has acquired
bytes that have yet to be decoded, the foreground releases the fence and
continues processing within the original deadline. The physical gate repeats
the check at send time. End-of-orders still requires a completed query write
before the first byte of its frame. Socket fencing, reader join and lease
checks still precede publication.

Reproduce with the pinned SDK and the in-memory peer on macOS from this checkout.
Use the project Python 3.12.16 interpreter for `python`.

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  python -IB tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source "$HOME/Applications/TWS API 1052.01/source/pythonclient" \
  tests/test_ibkr_active_order_observer.py tests/test_ibkr_bootstrap.py \
  tests/test_ibkr_runtime_lease.py tests/test_ibkr_wire.py tests/test_ibkr_io_ordering.py
```

All seven new timing cases failed on the baseline and passed after the change.
The five focused suites passed 240 cases under macOS and Python network denial,
with nine fork deprecation warnings. The 63 protected-inventory guard cases,
repository Ruff lint and formatting, and 585 existing synthetic identity,
execution admission and crash-recovery cases also passed.

Paper V1 acceptance still needs a supervised Paper observation and independent
coverage of account activity and retained historical obligations. The existing
operational register, per-order consent, funds and position checks, Stop and
uncertain-write recovery remain the execution path for subsequent acceptance.

### 2026-11-28 — Paper V1.0 acceptance after PR #96

The supervised T0 observer subsequently completed on a real Paper session.
The Owner attested to the external clients' outstanding order status. Historical
journals, both broker confirmations, daily audit records and period statements
corroborated the known executions. All four current digests matched the prior
local baseline. Independent account-wide working orders, historical byte custody
and a real cycle on the reusable operational profile remain unverified.
Enrollment and execution remain NO-GO. The [V1 acceptance record](IBKR_PAPER_V1_ACCEPTANCE.md)
contains the capability matrix, independent verification results, custody
alternatives and the remaining release conditions.

### 2026-11-28 — Phase 1 offline source lineage validation

On `f87fb6c`, a synthetic SPY manifest with an empty source list passed
validation and the report claimed source hashes were verified. A missing list
interrupted the whole report. Independent synthetic review also reproduced
wrong-symbol and processed-file substitutes with matching hashes, as well as
invalid acquisition timestamps.

The loader checks that the snapshot and its nonempty source list use the v1
writer's symbol, dataset and file layout. The latest source must identify the
published dataset, while older entries can identify prior incremental sources.
Each claimed raw path must resolve to its canonical location and match its
recorded hash. Each acquisition timestamp must parse and have a UTC offset of
zero. The quality report marks invalid symbols unavailable and still publishes
results for other symbols. These checks establish consistency against local
metadata. Source authenticity, timestamp accuracy and historical lineage
completeness depend on independent evidence.

The seven initial synthetic cases failed on the baseline. Thirteen further
cases failed on the initial candidate before the follow-up. The final focused
suites passed 499 cases with 937 calendar deprecation warnings. They cover the
data pipeline, validation, reporting, research, backtesting, admission,
compatibility and Dashboard research. The test process rejected Python socket
connections. Independent review passed its 11 synthetic cases, including ten
invalid variants, and verified full, cached and incremental snapshot reads.
Ruff lint and format checks passed for the changed Python files.

This change has a new protected source fingerprint that requires independent
source review. Paper deployment is disabled.

### 2026-11-28 — Paper V1.0 admission and order-echo review

On main `224202f`, the operational entry could accept a reviewed source
fingerprint, four historical file pins and foreground consent without consuming
independent account-wide working-order evidence. Enrollment, the operational
order entry and its socket boundary now refuse while that release prerequisite
has no verified input. The default launcher still reports the checkout
fingerprint with transport disabled. Prior source approvals apply only to
their original inventory.

With SDK 1052.1 and the synthetic peer, both BUY and SELL could previously
archive a full fill after an open-order echo added an OCA group or a what-if
flag. The regressions exercise the actual reusable order path and inspect the
persisted claim after reopening. A contradictory echo must freeze the attempt
and retain its reservations.

Independent synthetic cases also exposed contradictory singular protobuf
fields that the SDK collapsed while decoding account, funds, quote and terminal
status messages. The reusable boundary now compares each physical protobuf
payload's length with the decoded message size before using its evidence.
Reordered fields remain supported. Unsupported echo fields, uncorroborated
cumulative quantities and missing commissions keep the order frozen. Raw native cash and
quantity strings must pass decimal validation before SDK normalization. The
limit must also be divisible by the original decimal minimum tick. Classic
messages have their own token checks. Independent synthetic cases reproduced
malformed Classic account, order ID and position values being admitted, and
prices or fees outside the allowed bounds rounding back inside. Validation now
uses the original tokens before accepting the SDK projection. Supported
Classic position layouts v1, v2 and v3 have positive controls.

The development run passed 212 lifecycle, crash-recovery, native reconciliation
and client lease cases with SDK 1052.1 under macOS and Python network denial.
The 63 source-guard tests and both dashboard TypeScript checks passed. Run the
new cases with the same isolated SDK verifier:

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  .venv/bin/python -B -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source "$HOME/Applications/TWS API 1052.01/source/pythonclient" \
  tests/test_ibkr_reusable_execution.py tests/test_ibkr_reusable_classic.py \
  tests/test_ibkr_paper_operational.py
```

The [final acceptance checklist](IBKR_PAPER_V1_ACCEPTANCE.md#release-checklist)
records the accepted prospective custody decision, the historical SELL
conflict, separate Owner approvals and independent one-order reconciliation.
The earlier API-visible count of zero has its original scope. Independent
account-wide working-order coverage remains unverified. Operational enrollment,
Paper execution and final real acceptance remain **NO-GO**.

### 2026-11-28 — Prospective Paper acceptance review

The Owner ended outreach for historical account-wide order proof. The
[prospective cutoff decision](ADR_IBKR_PAPER_PROSPECTIVE_ACCEPTANCE.md) describes
how an independently reviewed current observation can support a single Paper
BUY, with an explicitly limited claim if provider-wide completeness remains
unverified. Known blind channels and unbounded intervening activity still block
the trial. The design requires a pilot-wide durable attempt limit in addition
to the existing per-order approval. A synthetic rehearsal rejects reuse of the
archived BUY approval for an otherwise eligible SELL, with no second order
write and the cash, fee and share claims retained. Operational enrollment,
execution and real acceptance remain blocked on this revision.

### 2026-11-28 — Supervised Paper BUY pilot implementation

The Owner authorized engineering for one one-share SPY LMT/DAY BUY in regular
hours on the existing Paper account. The operational entry authenticates the
reviewer's signed, scoped cutoff against an OS-administered public key,
the retained originals and the locked account history. A limited review keeps
account-wide coverage UNVERIFIED. A complete-scope receipt specifies its
verified instant. The offline preparation helper produces private binding
values and can check a completed packet against the same admission rules.
The [runbook and blank template](IBKR_PAPER_OPERATIONAL_V11.md#preparing-the-private-review-packet)
describe the reviewer and operator steps.

The durable first START spends the account's pilot before connection consent.
Both independent watermarks advance before the database commit. New receipts,
references, restarts and a completed archive cannot create a second attempt.
The physical write rechecks receipt bytes and originals, both clocks, current
native evidence, exact approved payload, lease, Stop, declared register head,
shorter pre-existing deadlines and risk. The local archive records independent
reconciliation PENDING and functional signoff false.

Synthetic review found that an inventory could omit the known pilot client,
and that insufficient signed funds could survive until the native cash check.
The intake now requires the known client and accounts for all retained cash
before enrollment or claim. The native check remains at execution. Development
verified the authenticated receipt, both grades, signed limits, the two TTY
decisions, crash and concurrency boundaries, changed originals and balances,
and post-archive refusal using synthetic inputs. No real reviewer key was
provisioned, no private broker evidence was collected, and enrollment,
execution and final real acceptance remain NO-GO.

### Personal Owner review for the single Paper BUY

The v2 cutoff draft carries evidence and trading terms. Enrollment records
`OWNER_REVIEWED` only after foreground TTY confirmation of the exact draft,
originals, account, source, cutoff, pilot and residual exposure. Replacing
the reviewed packet before the lifetime claim requires a fresh review. A
separate connection decision and `OWNER_APPROVED` for the exact native order
follow. The local record assumes the Owner controls the foreground terminal.
A process controlling the same terminal could impersonate its operator.

Synthetic tests exercised the terminal and refusal paths, changed evidence,
the lifetime claim, and retained holds. Coverage can remain `UNVERIFIED`.
The Owner still needs a fresh private cutoff and separate real-operation
authorizations. The historical SELL conflict and reservations remain in force.
The [Owner procedure](IBKR_PAPER_OPERATIONAL_V11.md#owner-procedure) covers
the first cutoff through independent broker reconciliation.

### December 1, 2026 — Scoped cutoff preparation

Offline replay of a completed real Account Summary capture recovered the
bound account and both exact USD values, `AvailableFunds` and `TotalCashValue`.
A separate real positions acquisition had a complete empty stream through
`positionEnd`. Two Account Updates attempts ended `NOT_COMPLETED`; partial
replay cannot establish a completed snapshot. These acquisitions cover
different times.

The review tool's `--review-bindings` mode accepts `--cash-capture ID` to
derive those values, acquisition times and hashes directly from private
evidence. The T0 observer adds an opt-in `--save-private-original` for a
separately authorized observation. The private record preserves the request
scope and broker evidence separately from Owner statements.

In historical Audit Trail PDFs, `ExecutionReport` messages with
`ExecTransType=New` and `ExecType=Filled` matched the account, execution ID
and order reference on independent Flex confirmations. Other messages with
`ExecTransType=Status` and `ExecType=Filled` repeated an earlier filled
status. Counting every occurrence of `Filled` would overstate executions.

Missing for the scoped design is a real daily activity export that can be
read with its selected account or supervised session, day and event scope,
including an interpretable quiet interval. The December 1 cutoff remains
NO-GO. This work authorized no new broker session, enrollment or order.
See the [scoped observation decision](ADR_IBKR_PAPER_PROSPECTIVE_ACCEPTANCE.md#december-1-scoped-observation-decision).

### December 1, 2026 — Scoped Owner review sources

The original supervised cutoff ended NO-GO. Subsequent private exports
established that the quiet-day Expanded Audit Trail has readable FIX status
messages and the native Account Window CSV distinguishes an empty security
table from separate cash rows. Neither file supplies a broker watermark or an
authenticated account selection. Both were saved after the original cutoff.

The scoped packet builder reuses the retained draft, six-channel inventory,
history and exact terms, preserves each original, and replays Account Summary
and T0 native messages. Owner statements enter the existing foreground review.
The scoped grade stays UNVERIFIED. An in-window activity message, ambiguous
source, open order, position or conflicting balance stops admission. The same
operational register, preconnection claim and risk checks apply. The outstanding
source demonstration is a real read-only T0 query that retains the original wire
for replay. No real trial or enrollment has been authorized.

## Scoped Audit Trail temporal contract (2026-12-02)

New scoped packets bind the Owner-selected report day to a pre-window native
print and compare it with a second print of the same view. The collector checks
complete visible records and occurrence counts, both print/save times, and the
observation clocks. The later print still limits the activity visible to the
program. The private Owner review retains the all-account grade UNVERIFIED.
Legacy single-print packets can be examined under their original parsing rules.

The operator rehearsal used a private temporary directory, two synthetic native
PDFs, the offline baseline CLI, the existing SDK with synthetic query peers, and
packet readback. A separate read-only regression on the retained failed sample
reproduced the legacy date rejection and the absence of a prospective baseline.
The existing record set matched its pre-check digests. The operational PTY
regression exercises historical holds, the one-attempt gate and restart refusal
under network and production-custody denial. No real trading session was opened.

### 2026-12-07 — Bounded Paper ingress before order admission (local audit candidate)

The first operational BUY admission now permits the reader to finish publishing
input between writer-fenced checks. The original acquisition deadline and the
existing financial, cutoff and session clocks bound the drain. Approval and
physical write still require strict ingress checks. Admission re-encodes both
the acquired arguments and the canonical proposal before recording the sources.
An operational attempt can record a fixed-schema primary failure before cleanup.
Cleanup diagnostics confer no authority and cannot release a reservation.

The pinned-SDK synthetic regressions cover both buffering and queue handoff,
already published and already projected frames, changing inputs, deadlines,
payload binding and failed diagnostic storage. The v2 and v4 synthetic PTY
flows verify completed-order archival. The original exception in round eight
remains UNKNOWN. This branch has no deployment or new pilot authorization.

### 2026-12-07 — Remediation of independent Paper admission findings

The candidate binds the actual cash assessment expiry and foreground reply
clocks to the pre-send guard. It rechecks acquisition time and ingress after
the admission journal commit. Fatal reads publish a fault before unlocking
ordered I/O. Attempt diagnostics end before archive hashing. A failed optional
journal-only note permits mandatory cleanup writes only on proof of an unchanged
durable revision and transaction boundary. Transport connection failures retain
their first exception through SDK translation and resource cleanup. Independent
re-audit is required. The historical round-eight primary exception is unknown.

### 2026-12-07 — Second Paper re-audit candidate boundaries

- The attempt mutex covers the fence decision, durable commit and in-memory state
  publication, seal and teardown. Connection operations serialize under a bounded
  lock and reject re-entry during SQL. A writer owns rollback only after its own
  successful BEGIN. Optional failure requires an idle, unchanged revision.
  A failed commit acknowledgement, failed rollback or revision mismatch fences
  writes. A successful append checks its materialized revision after COMMIT.
- Acquisition uses its original monotonic end through the source commit, final
  socket-pending inspection and review construction. The first prompt write
  checks this end after foreground validation, rendering and terminal setup.
  Human response time uses the existing approval and financial deadlines.
- Read the paired approval clocks at the answer terminator, before decode,
  terminal restoration and newline output. Validate the answer and foreground,
  then bind the recorded clocks. The physical guard rechecks the original expiry
  after risk, custody, revision and ingress checks.
- Capture the first exception object and sanitized metadata under a memory lock.
  The reader publishes under ordered I/O. The session owner writes diagnostics
  outside the transport fence. Close, evidence and join still run after failure.
- The seal precedes directory sync, hashes of the attempt, declaration, native
  evidence and their locks, and DONE. Release resources in reverse order while
  preserving the first error, including failures during register initialization.
- Only the synthetic fixtures report an answer time without a terminal. The original
  Reader audit expected a translated ValueError. The new contract requires the same
  injected OSError object. Its admission and physical-write assertions still apply.
  The historical first failure remains UNKNOWN. This candidate awaits independent re-audit.

### 2026-12-07 — Execution lifecycle closure candidate

The third audit observed a frozen digest at the DONE entry and stopped before
the register write. The candidate checks the attempt fence, SQLite transaction
state, stored revision and bound checkpoint before sealing. After sync and
hashing it rechecks the sealed revision under attempt ownership at the register
handoff. The register still validates artifact hashes and custody independently.

Transport close attempts wake, SDK disconnect, physical close, bounded reader
join and residual inspection independently. The closed event records socket
and reader confirmations. An unconfirmed transport keeps its execution lease
until process exit. Lease acquisition and entry roll back their own descriptors
on failure while preserving the original exception. Historical round-eight
failure remains UNKNOWN. This local candidate requires independent re-audit.

### 2026-12-07 — SQLite ownership across archive publication

The fourth independent review observed a checkpoint change after the final
digest comparison. The rejected candidate returned ARCHIVED with a mismatched
durable DONE. The new handoff holds an attempt BEGIN IMMEDIATE in DELETE
journal mode while it verifies the sealed revision. It reserves the native
journal before syncing the directory and collecting the bound file hashes.
All current-session database hashes reuse open descriptors because closing
another raw descriptor in the same process can release SQLite's POSIX locks.

The register retains its existing witness, transaction and post-commit readback
order. Both evidence reservations cover that readback. Neither reservation
writes evidence pages. Acquisitions use the existing 100 ms SQLite timeout.
A missing commit with advanced witnesses blocks reopening. A lost return after
a real commit preserves the one durable DONE for verification on reopen.

On the local offline SDK/FakeSocket harness, both v2 and v4 archived and
reopened with matching hashes. Separate-process writers received SQLITE_BUSY
after digest collection, before register commit and during commit readback.
A later external change produced archive_changed. The original before-DONE
probe propagates the writer's busy exception. An independent register read
found zero durable DONEs. The earlier revision-change probe still refuses publication. The original
real-clock pre-admission limitation remains open. Historical round-eight
first failure remains UNKNOWN. This candidate awaits independent re-audit.

### 2026-12-07 — Versioned Paper archive candidate

The attempt and native writers each export a bounded SQLite image on their own
connection under a short DELETE-mode reservation. Each copy must reproduce the
writer's confirmed rows and checkpoint. An intervening external SQLite commit
invalidates its writer revision. The new register DONE contains both images and
the declaration, with a version and an 11,000,000-byte combined limit. The
register validates those exact bytes against the writers and replays the recorded
wire, approval, native receipts, fees and identity using the pinned SDK. The
existing register transaction commits the body, DONE and risk checkpoint together.
Reopening replays the persisted body. Earlier archive rows retain their original
file-digest and custody checks.

The isolated SDK/FakeSocket selection passed 48 directed cases in 36.64 seconds.
The PTY harness emitted six forkpty deprecation warnings. Both original native
counterexample schedules also passed a separate run. A competing commit at the
final attempt revision left zero DONE rows and the full 105 synthetic cash hold.
A native reader preserved an independent SQLite writer's reservation. A later
commit changed the working native checkpoint to zero receipts while the durable
archive still replayed one receipt from one row. The v2 and v4 fixtures each
reopened with one DONE, all 840 in retained synthetic obligations and a consumed
Pilot. A rehashed corrupt archive with matching test witnesses failed semantic
replay. A denied second witness or register commit froze reopening, and a lost
readback or post-commit release error retained exactly one durable DONE.
Twelve changed Python files passed Ruff lint and format checks. Independent
targeted review is pending.

### 2026-12-07 — Admission cash summary in snapshot replay

Publication and reopen now compare the approved native cash summary with the
registered decoder's state at the last complete packet of the bound admission
wire prefix. The callback count must match the bound callback prefix and the
account summary stream must have ended. The existing decoder checks the account,
request, USD currency and required tags. The archive compares the complete tag
map and its Decimal amounts at that point.

The original independent 1900-versus-zero case reproduced one durable DONE on
the parent. After the fix it refused with archive_admission_summary and zero DONEs.
An independent disk read found POTENTIALLY_SENT, a 105 active hold, 735 retained
and a consumed Pilot. A separately seeded inconsistent archive with valid
witnesses failed reopen with the same diagnostic. A prefix ending before the
summary replies also failed. The original three independent cases and ten
directed repository cases passed offline, including v2/v4 and BUY/SELL restart.
Ruff lint and format checks passed on both changed Python files. The PTY fixture
emitted six forkpty deprecation warnings. Independent targeted review is pending.

### 2026-12-08 — Snapshot Archive protected inventory delivery

The Dashboard check pins the scoped temporal revision to integrated main
`4e9fd363e464d7b5ba309bbb47422834cafe97fc`. The next revision records the exact
modes and SHA-256 digests from audited commit
`3d9af08d0b4b573ffd6b98972889997c10755fec` for 16 modified protected paths and the
new `src/alphaforge/ibkr/paper_archive.py`. The checkout matches all 188 reviewed
files, and this delivery changes only the Dashboard check and this record.

Both Dashboard boundary tests passed. In an isolated checkout the guard
rejected worktree, staged, and committed changes to the archived source, as
well as a committed, unregistered protected path. Ruff lint and format checks
passed for the changed script. Real IBKR Paper acceptance remains pending.
