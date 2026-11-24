# Independent Paper local recovery implementation audit

Date: 2026-11-23. Requested role: independent Astra High targeted review.
Baseline: `8b5fab7dc6d23a321c26e94610e6d307c8582943` (merged PR #83).
Candidate: `feature/paper-local-presend-recovery` in the isolated safe-recovery checkout.

**PASS for the final reviewed implementation under its explicit honest
Owner/local-runtime trust model. No unresolved blocking finding. This is not
approval to close a real Slot, deploy, connect, send an order, spend money, or
change TWS. Real Slot eligibility was not inspected or certified.**

## Scope and decision

The reviewer read the complete candidate diff, policy/module/tests, relevant
persistence/wire boundaries, and original Git revision
`025cbb534304ad25c1a4bd7c25b5a8b7da356d65`. No production code was edited by this
reviewer. Independent fictional attack tests and this report were added. No real
Slot, private evidence, credentials, secrets, TWS, or Broker was accessed.
This is a targeted increment review, not a new full-engine or SDK audit.

Conditional local non-send is defensible without account-global historical
zero-activity proof: original acquisition failed before final approval, and durable
send declaration precedes order send. Exact replay, complete retained history and
honest provenance/custody are required. The original 147-file Git source inventory
and documented path/deployment checksum were independently recomputed and match
the two exact allowlisted pins.

The prior file checksum binds bytes; its prior origin and uninterrupted custody are
Owner facts, not authenticated timestamps. A wholesale replacement with rewritten
anchors and dishonest premises is outside the stated model. Unknown provenance
cannot be replaced by accepting risk. Global Broker history and other clients/manual
activity remain NOT_VERIFIED; the strict historical policy has not passed.

## Findings and resolution

### Resolved blocking issue: uncertain append and stale successor cleanup

The developer identified an inherited failure when a successor send declaration
committed but append raised before the adapter advanced its memory state. This
reviewer reproduced the old behavior in an intermediate run: recovery failed with
`buy_recovery_checkpoint`. This was replay-evidence corruption, not a demonstrated
send or eligibility bypass.

The reviewer then identified a remaining gap in the first remediation: catching
exceptions only inside `store.append` leaves later `root_state` and `prefix`
updates exposed to interruption. Final `paper_buy_successor.py:49-56` fences before
the durable operation and clears the fence only after both memory updates. Further
append/revision checks reject a fenced adapter.

Eight independent cases interrupt before commit, after the durable operation,
before root-state assignment, and before prefix assignment, using classic and
protobuf fixtures. All pass: stale cleanup cannot append, persisted state remains
replayable, reservations remain retained, and no execution authority results.
Developer physical-boundary cases also pass: declaration-only and a one-byte
partial order write remain POTENTIALLY_SENT and cannot be locally recovered again.

### Resolved evidence-clock consistency gap

The coordinator identified that local candidate construction discarded the verified
teardown bound that the older strict-history policy checked against its coverage.
The reviewer agreed that internally consistent future-dated evidence must fail the
narrow historical policy. Final candidate validation requires teardown no later
than current UTC, and replay independently requires closure no earlier than the
reconstructed wire/callback teardown bound. Monotonic teardown delta remains bounded.

Developer future-evidence mutations and six independent classic/protobuf cases
pass: wall-clock rollback during Owner review blocks without mutation, exact
teardown equality is accepted, and a closure one microsecond before teardown is
rejected even when its approval interval is internally valid. This does not
claim independent authentication of historical wall-clock time.

### No unresolved classification, policy, or authorization defect found

- `paper_local_recovery.py:55-83` requires the original strict header, actual
  source/deployment pins, Paper functional identity and the narrow failure shape.
  `candidate` requires the original byte anchor, revision consistency and existing
  exact wire/callback replay. Missing, conflicting or unsupported evidence blocks.
- `paper_local_recovery.py:144-206` holds canonical Slot/client ownership across
  exact controlling-TTY closure consent, repeats source/evidence checks afterward,
  rejects native artifacts and appends one retirement. Duplicate closure blocks.
- Successor claim and replay bind local closure to the functional profile. Changed
  account/client identity, strict/foreign profiles and replay substitution block.
  Claim/reservation is durable before transport construction.
- Fresh terms disclose local-only recovery and unverified global history. Default
  CLI behavior is inert; invalid/mixed selectors fail before Owner-home resolution.
  No fallback converts missing strict history into local approval. CLI results
  preserve policy labels from canonical recovery.
- Replay binds the original prefix, retirement evidence, exact premises, approval
  purpose, state changes and successor profile. It does not authenticate a
  self-consistent wholesale history rewrite.

## Actual independent verification

Before the final clock-only hardening, the complete independent affected matrix
passed: **292 passed, 35 warnings, no failures or skips, 121.06 seconds** at source
inventory `976ac1234c200ac1dd7f1abe0ec76cca1226f6900bb02b992f9d8350f50ac725`.
Its selection was:

- `tests/test_ibkr_paper_local_recovery_audit.py` (35 independent attack cases in that matrix).
- `tests/test_ibkr_paper_local_recovery.py`.
- `tests/test_ibkr_paper_buy_presend.py`.
- `tests/test_ibkr_paper_buy_workflow.py`.
- `tests/test_ibkr_paper_functional_audit.py`.

After the clock-only hardening, the final frozen-source run of all local recovery
and independent attack tests passed: **121 passed, 11 warnings, no failures or
skips, 29.68 seconds**. This comprises 80 developer cases and 41 independent cases.
The final source/test fingerprints are below. The older strict-history/workflow
and functional-audit files were not rerun again after the clock-only change;
the final local suite exercises the real launcher and functional successor as well.
No claim is made that the 292-test matrix ran at the final source digest.

The actual launcher/PTY flow, separately consented local closure and functional
successor, interrupted final approval, locks, process exits, duplicate attempts,
partial writes and physical financial/source gates were exercised on fictional
state and fake transport. Independent additions cover post-consent source failure,
every native sidecar, exact-answer deadline expiry, same-inode byte drift,
account/client changes, claim/header profile substitutions, invalid/default CLI
routing and uncertain-commit bookkeeping interruptions.

Execution used candidate `.venv/bin/python -I -B` with
`tools/verify_ibkr_supervised_lifecycle.py`, pinned SDK 1052.1, the Python socket
denial audit hook and macOS sandbox. The sandbox denied all network and reads
under real AlphaForge state, `.ssh`, `.aws`, Keychains and `.env` paths. No real
action command was used. Ruff check and format check passed for the independent
test file. No independent full-repository run or dependency installation is claimed.

Warnings were fork-in-multithreaded-process and exchange-calendars/NumPy timedelta
deprecations; no hang or assertion failure occurred in the final run.

Intermediate failures are retained in the review history: two early independent
client-change tests accidentally used the fixture's existing client value and were
corrected; a later intermediate run reproduced the inherited declaration-commit
cleanup defect. An intermediate 288-pass run preceded the final pre-fence change
and is not final acceptance. The acceptance runs above supersede those intermediate
results, with their exact source scopes preserved.

## Exact reviewed fingerprints

Launcher source inventory: **161 entries**,
`a1cee8fde7df8953f2c49648033ff26444f273e3bb1e536532872b13cafb8b7b`.
It covers all `src/**/*.py`, `tools/**/*.py`, `uv.lock` and `pyproject.toml` using
the launcher's canonical JSON hash construction. The final code/test fingerprints
are recorded after the 121-test run. The decision document's adapter-explanation
paragraph was also reviewed. Documentation-only delivery edits do not change the
protected source inventory.

| File | SHA-256 |
| --- | --- |
| `src/alphaforge/ibkr/paper_local_recovery.py` | `093d781ca6111385a4c85081bb0460bc5f359c0b5872570c25afe7e0050f9f9f` |
| `src/alphaforge/ibkr/paper_buy.py` | `215815af6015223980f7676680513fa178361bcd0c84d035e011bfd7f2b2b2ac` |
| `src/alphaforge/ibkr/paper_buy_presend.py` | `cefcda9822143369b6e1089626e34822dfc89925398d8a536a8c425c17180423` |
| `src/alphaforge/ibkr/paper_buy_successor.py` | `02517ed4098c15fda6b841c8575d5c1ab458798aab73c2ff28a31ad8a224d359` |
| `src/alphaforge/ibkr/paper_buy_workflow.py` | `b406bb20085c56b904f62db2e24b0258f0f454204f6ae051450d246a3c3675c7` |
| `tools/ibkr_paper_buy_workflow.py` | `6a99b4229102142ade3386a78418b82443c7c39bee3ab88f579822ff191eefc8` |
| `tools/verify_ibkr_paper_workflow_process.py` | `0998d1c594177a238caa4648bae0d9340905b6e454a5a05be053053410eb9913` |
| `tests/test_ibkr_paper_local_recovery.py` | `04f97a0522fc86feeb0c5b55ce4e9668217e91124838424cf20b5e4e5c7e5096` |
| `tests/test_ibkr_paper_local_recovery_audit.py` | `36a2acae810d55adde9df92b4fd2733a7ac877d6f817fc67fe9a93f0efc0c380` |
| `tests/test_ibkr_paper_buy_presend.py` | `17ed585392393b4a0fdffa10efbaa88fdd64b4fb2589bdde934ef8e7dbf6c5fd` |
| `tests/test_ibkr_paper_buy_workflow.py` | `28dfbaa844040a6f833ff181fae21e44f7ea73e356c9eaee85afec4d80411c80` |
| `tests/test_ibkr_paper_functional_audit.py` | `154025bcc2a85c61cb3971892bce0a2e496f935d496c078210a1648325e7af6b` |
| `docs/IBKR_PAPER_LOCAL_RECOVERY_DECISION.md` | `fbe9f53b2ce38529075e79af43afb2db37b0d710c72125cc450a0c6e2c33a1d7` |
