# Pre-send resolution candidate: independent review

## Operational Owner workflow incremental review, 2026-11-21

### CI-only test remediation follow-up

CI run 44901795275 for `531e509244b7a62bbb9734640ae32651989b00d0`
failed one SDK-independent test (7,332 passed, 872 skipped). Ordinary CI pytest
correctly hit the non-isolated-Python gate before source selection, while the
test assumed the isolated verifier's environment. Only the test expectation and
records changed; no production gate, source pin or guard ordering changed.

The same independent Astra High reviewer verified the exact rejection in two
actual no-SDK processes under both network-denial layers: ordinary Python
**1 passed in 0.56 seconds**; isolated Python **1 passed in 0.57 seconds**.
Each reported one existing third-party deprecation warning. Private-state/TTY
failure sentinels remain, no case was skipped and assertions were not weakened.
Ruff/format/diff checks passed. No new finding; the production review below
remains applicable. Full prior matrices were not redundantly repeated.

Final test-file SHA256 superseding its earlier table entry below:
`88c878d2248a386713040874c821f99a1c95a905717e705d363c88f32eabedd5`.
All production and harness fingerprints, including the executable aggregate,
remain unchanged. Only a new pushed HEAD's CI can establish repaired CI success;
that exact result is recorded in PR #80.

### Initial operational increment review

Incremental base: `51c53bb49b4ba1758770d8819c68ac2d072acaf1`. A separate Astra
High thread reviewed only the newly connected Owner approval and successor state
boundaries. The original offline-candidate audit below remains preserved; it was
not presented as review of these new operational permissions.

Final result: no unresolved blocking finding in the incremental scope. The
reviewer confirmed that the path now reaches the existing issuer after actual
controlling-TTY decisions, atomic claim/new reservation in the original Canonical
Slot, fresh cash/quote collection and final per-order approval. It does not stop
at claim. Recovery distinguishes released original reservations from occupied
successor reservations and UNKNOWN/partial risk. No runtime authorization was
granted by the audit.

Independent actual verification under fixed SDK, OS network denial and Python
socket audit denial:

- **161 passed in 82.57 seconds**, covering workflow, affected compatibility/core
  and 15 external adversarial cases, with eight multithreaded-fork deprecation
  warnings. Crash tests actually completed.
- The same 15 external cases, strengthened to assert exact rejection diagnostics,
  subsequently passed in 2.63 seconds; these are not 15 additional cases.
- Tests exercised actual-launcher new processes with a real controlling TTY and
  FakeSocket, final Ctrl-C, rejection of stdin approval without a TTY, nested
  reservation/declaration/header tampering, old identities, historical soft/hard
  links, and an inert default process without private-state/TTY/socket access.
- Nine Python files passed Ruff lint/format and diff whitespace check.

Implementer results are distinct: 210 focused/core passed in 79.54 seconds, and
32 affected original BUY wire cases passed in 101.80 seconds. Whole-worktree Ruff
lint/format (333 files) passed. These are not new GitHub CI results; exact HEAD
and its new CI run are recorded in PR #80.

History originals still require explicit Owner judgment of account, timezone,
all pages, all clients/manual activity and historical scope. Imported files cannot
carry approval. Software does not authenticate Broker origin or completeness.
The developer/reviewer used only synthetic evidence. The coordinator's separate
in-memory real-history compatibility check is documented in
`IBKR_PAPER_BUY_HISTORY_COMPATIBILITY.md`, not attributed to independent review.
No real Slot closure, Broker/TWS action, deployment, retry or merge occurred.

Independently verified executable source inventory:
`df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059`.

| Frozen file | SHA256 |
| --- | --- |
| `src/alphaforge/ibkr/paper_buy.py` | `0a6db1c6618c6e74696f667fc708a8f1c9bab891d1a443415a10d901021840cf` |
| `src/alphaforge/ibkr/paper_buy_presend.py` | `eeb30d0410f9d1fb98f42ee9bba34f2fbaf183e71f44dcfc727e9310fe907532` |
| `src/alphaforge/ibkr/paper_buy_runtime.py` | `68575704695d33a6633b6dfbaeea4097740ee228856533d04adbf501d7497e20` |
| `src/alphaforge/ibkr/paper_buy_successor.py` | `50bc1d41757ad6b0cf3e467f13d838aa7080f0dddb823208583223c701c8b069` |
| `src/alphaforge/ibkr/paper_buy_workflow.py` | `8a9ff6169900386455a51bf72a5003b162223c72329ffcff26cd8b6221c10812` |
| `tools/ibkr_paper_buy_workflow.py` | `6560e98a11c8b38330355af18e9f942f9add28a889792f4fd28693ee5e9619e2` |
| `tools/verify_ibkr_paper_workflow_process.py` | `bd9d17eee261303fe0bf34033197060b851ad56d6ca99cc8d401629bc625f5ed` |
| `tools/verify_ibkr_supervised_lifecycle.py` | `ab9402ab20faa60b19cae1626af20088fe627629170c0a75e936b2a89f98ac73` |
| `tests/test_ibkr_paper_buy_workflow.py` | `fa853010c8a4412bf13a3ef5bdb9ae1225956e5f8b65b5670541431b0f24f7d3` |

The coordinator later added only `-B` to documented Owner commands. No reviewed
source/test file or executable source fingerprint changed.

## Original offline-candidate review

Date: 2026-11-21. Base: `6304758552ed675e48f466e1dad4dd2b5c478b89`.
Development and the separate independent review used Astra High threads. The
review covered only the new offline financial state-recovery boundary and its
integration with Slot replay, not a full-engine audit or runtime authorization.

## Final result and remediation

The independent reviewer accepted the frozen candidate within its documented
trusted local Python and explicit Owner-history-review scope. No unresolved
blocking finding remains in that scope. This is not approval to close the real
Slot, deploy an operator entry point, or start another BUY.

The reviewer reproduced one grouped P2 finding in both Classic and Protobuf
fixtures: callbacks could predate their packets, a server handshake could precede
API hello completion, and initialization callbacks could occur after subsequent
queries. The original development branch now validates the complete causal
ordering. Independent external probes confirmed all six mutations reject after
the fix. No separate remediation PR was created.

Independent final verification used fixed official SDK 1052.1, isolated Python,
Python socket audit denial and the macOS deny-network sandbox:

- 172 focused/core cases plus six independent adversarial cases: **178 passed
  in 10.54 seconds**, with four existing multithreaded-fork deprecation warnings.
- Ruff check and format check passed for the four changed Python files.
- `git diff --check` passed.

Implementer verification separately recorded 172 focused/core cases passing in
9.90 seconds and 32 affected wire-integration cases passing in 102.17 seconds.
The latter preceded the final bounded offline temporal-validation changes;
neither result is represented as a full-suite or GitHub CI result.

## Trust boundary and remaining activation work

The candidate checks the entire supported legacy failure, checkpoints, native
writes, callbacks, approvals, local process/client leases and historical review
coverage. Closure appends atomically, preserves the old attempt and releases its
recorded reservation once. A new identity claim requires a different fresh
authorization and remains execution-disabled in the same durable Slot.

Original Broker history requires personal Owner adjudication of every page.
Hashes bind the supplied bytes; they do not authenticate Broker origin or
independently prove their content. `broker_history_verified` remains false.
Recovery validates committed closure grammar, hashes, history manifest and
approval, without rerunning the official SDK. Arbitrary local Python rebuilding
an entire journal and approval is outside the documented trusted-owner model.

There is no real approval UI, import tool, successor issuer or new launcher.
Existing launchers still reject every existing Slot. Any future integration
requires separate review, exact deployment and authenticated operator consent;
missing evidence or Owner approval continues to block actual closure. No real
Slot, private Proposal/Evidence, Broker, TWS or execution deployment was accessed
by either development or independent review. The coordinator's separate
read-only preservation check is not attributed to this reviewer.

## Frozen reviewed files

| File | SHA256 |
| --- | --- |
| `src/alphaforge/ibkr/paper_buy.py` | `df0f9abaf491fd6f4421afb15cbe41c0f550206d1b5f26f67a216b959ac21f14` |
| `src/alphaforge/ibkr/paper_buy_presend.py` | `2ee2c3ee39cfe3832776cd8677d13c3330cc55c730ac61b3e499e45f3ece4ce1` |
| `src/alphaforge/ibkr/paper_buy_presend_evidence.py` | `e7d4353a26eb1e67d0e855ccff8856dd0bdf775613dfaac7bcad66be29ad756d` |
| `tests/test_ibkr_paper_buy_presend.py` | `b87496370182027b3255b4b3a932439e63038319c3daa4eabf396e3d9fa19bec` |

GitHub delivery and exact CI results are recorded in the PR. No merge,
deployment, real closure or real Broker validation is implied by this audit.
