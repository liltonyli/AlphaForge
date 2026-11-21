# Independent Astra High cash diagnostics review

## Operational-entry incremental review, 2026-11-21

Incremental base: `4a667f599cbd925d9c94d735c43d52b277abeff1`. The separate Astra
High thread reviewed only the new read-only acquisition authority, Owner entry,
cleanup/evidence handling and associated tests. The earlier offline-only audit
below remains historical and was not reused as acceptance of this new authority.

Final result: accepted within this bounded software scope; no unresolved finding.
Two P3 findings were corrected on the original branch: argparse accepted option
abbreviations, and documentation overstated source/UTC checks on receive I/O.
Exact options now reject abbreviations. Documentation distinguishes authorized
open/connect/write, lease/monotonic receive guards and unconditional disconnect.
No shared transport logic or existing connection gate was changed for these fixes.

Independent actual verification:

- Initial frozen entry/analyzer matrix: **126 passed in 11.04 seconds**, including
  ten fresh-process actual-launcher/FakeSocket paths and eight connected forbidden
  SDK-method probes.
- Ten independent adversarial cases passed: initial run had nine passing cases
  and one fixture failure because the reused fixture incorrectly required nonempty
  wire for pre-socket expiry; that case passed with an independent fixture in
  0.04 seconds, confirming zero socket and preserved empty evidence.
- After the two bounded P3 fixes: **19 passed in 1.34 seconds**. The earlier native
  matrix was not redundantly repeated for parser/docstring/documentation changes.
- Five added Python files passed Ruff lint/format; diff whitespace check passed.
- All tests used pinned SDK where required, OS network denial and Python socket
  audit denial. The reviewer did not access real private evidence or run a real
  observation, connection, TWS action or BUY.

The closed profile permits only hello/startAPI, the exact four-tag summary and
matching cancellation. It does not require changing TWS permissions, read back
those permissions, authenticate Paper cryptographically, or upgrade old gates.
Paper identity remains fresh Owner attestation plus matching callback binding.
Incomplete/unproven cleanup is retained; no cash result grants financial or
execution authority. The upstream missing-field cause remains unknown.

Final independently reviewed SHA256:

| File | SHA256 |
| --- | --- |
| `src/alphaforge/ibkr/cash_readonly.py` | `5dd77f931cb5578a3e57d4b4ef89c19638eb6ae084d5d8197723aa2f4c9a65d1` |
| `tools/ibkr_cash_readonly_once.py` | `8639e969bfc7b5c46b85a6d600db3b9109e9d1d3cfdfcca784cf167e2688affb` |
| `tests/test_ibkr_cash_readonly.py` | `3e3c40657ef0b9428787fdf5c3eae5b855df56e55466f3566a956fba091798c9` |
| `tests/test_ibkr_cash_readonly_wire.py` | `a9a786062274414a65456bb0b0cd3e089ce988c95db9c47a797ef844c1f3dffb` |
| `tests/ibkr_cash_cli_harness.py` | `ca813094817cf5553932205e94a6f8f6fb3b69c93ba0613c3ab1aa7c611c2352` |

The review-time design-document hash was
`c3f33c2237454b46429968829470f1e3d37397c07c890ac183365cd605ca4ae8`.
The coordinator subsequently filled only the actual source fingerprint and added
`-B` to the documented commands. Final design-document SHA256:
`abbfdd1fbcb28a7ac8820255dd8114ca7a0a22c70ea970ed54630ca2ad8afe6e`.
Frozen executable source inventory:
`2d746b7b60aabf80efc1abe35210c2216b4b9506588e02f8d90e1d8f3c9162b1`.
Exact new HEAD and CI are recorded in PR #79; old-HEAD CI is not new validation.
This review is not real-run permission, deployment or cash-source verification.

## Original offline-only review

Date: 2026-11-21. Baseline: `6304758552ed675e48f466e1dad4dd2b5c478b89`.
A separate `gpt-6-astra` / `high` thread reviewed only the added offline cash
diagnostics boundary, its synthetic tests and contract. It was not the developer.
This is technical review of a candidate, not Owner authorization, deployment
acceptance, authenticated cash evidence or an upstream-cause determination.

Final result: accepted within this limited offline diagnostic scope; no unresolved
finding. No BUY policy, execution path or cash substitution was introduced.

P2 was found and corrected in the original branch: a diagnostic freshness check
accepted exactly 60 seconds while the existing financial contract requires less
than 60 seconds. The final strict comparison and 59.999999/60/60.000001-second
tests preserve the original boundary. Initial independent adversarial checks
were 10 passed / 1 failed; the failure was this boundary.

Final independent actual verification:

- All added focused tests: 49 passed in 0.22s.
- Independent adversarial probes: 11 passed in 0.09s.
- Ruff lint and format passed for both Python files.
- Both test runs used isolated Python, the integrity-pinned local SDK, Python
  socket audit denial and the specified macOS network-denial sandbox.

Review covered actual request bytes/completed writes, complete inbound framing,
official classic/protobuf decoding against retained callbacks, account/currency/
request/end/order/time consistency, fixed redaction and permanently false
authority fields. Caller-controlled evidence/SDK provenance remains the documented
trusted-local boundary; matching local bytes does not authenticate a Broker.

The reviewer did not access real Slot/Proposal/Evidence, run the execution CLI,
connect to Broker/TWS, alter code, or repeat the full repository audit. Historical
replay and post-merge CI facts in the design document were checked by the
coordinating agent, not independently re-established by this reviewer.

Final reviewed SHA-256:

| File | SHA-256 |
| --- | --- |
| src/alphaforge/ibkr/cash_diagnostics.py | 7d784d9e82374865107fbb08e2bc9d968b1c450f577b29d8415513bcd2dff011 |
| tests/test_ibkr_cash_diagnostics.py | cd72a962fc06f7d6d0974b908e5b80c7ca2ba37b470417d591283fbcee899736 |
| docs/IBKR_PAPER_BUY_CASH_DIAGNOSTICS.md | 548424ecab822027c4447a7fb8d6dbe32daa923f13b15abe6b26da89932056a2 |

The upstream reason for missing SettledCash remains unresolved. No new real
acquisition profile, execution approval, Slot closure or deployment is enabled.
