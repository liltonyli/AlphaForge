# Independent incremental Account Updates review

Final disposition: accepted within the frozen incremental software-review scope.
No unresolved finding remains in the reviewed delta. This is not authorization
for a real Broker observation, a TWS action, funding admission, or BUY execution.

Review target: `/private/tmp/alphaforge-account-updates-dev`, based on commit
`41330d84414059107dd3b4c1260ade495a7dd09c`. The ten-file frozen manifest was
independently compared with actual bytes before and after final tests. All
matched. Additional coordinator documentation is outside this frozen manifest.
No production source/test file was edited by this reviewer.

## Exact fingerprints

- Source inventory: `f1e82907679e2f5e57dcf88738ef23d08fc864045a73399585c4ba295b142b4c`
- Frozen manifest: `57bbf19b3a8b3d963a262635f69f6545310d67ddf28622263454b629d61d5e77`
- Complete delta patch: `02fef913d8222b80c9d8146bfbb9deb06f6ba794e4579150800edbd5cefb79fc`
- Pinned SDK source inventory: `247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`
- Independent adversarial test file: `2a9bb6bfe6f2af9a43b16c6e10d500492ab58df34a5bb32672e6085f83c2b899`
- Independent runner: `c9be2fa1734fc5d4e2c1e0864bfc4a5bca4de0c92e98b077939c8f8cafb5e213`
- OS deny profile: `a2b2debe635976facbbf6c56043f712cc91f5bb384771191a6983419891ed217`

The exact per-file source, test, tool and document SHA256 values are preserved in
`/private/tmp/alphaforge-account-updates-independent/reviewed-fingerprints.json`.

## Findings and resolution

One P3 fail-closed consistency issue was independently reproduced in the initial
candidate. A direct inactive `reqAccountUpdatesProtoBuf` call raised an exception
without setting the boundary violation flag. A caller catching that exception
could subsequently complete an otherwise permitted observation and obtain
`DIAGNOSTIC_READY`. No forbidden wire bytes or funding/execution authority were
observed. The developer replaced the guard with the existing `_deny` mechanism.
The frozen developer regression and independent valid-protobuf adversarial test
both prove that a caught direct-helper denial prevents a subsequent subscription.
This finding is closed.

One documentation clarification distinguished the 60-second Owner input deadline
from the 30-second post-approval acquisition bound. The frozen document states
both accurately. No runtime change was required for that wording.

## Final independent verification

All final SDK/pytest executions used the candidate's Python 3.12.16 environment,
protobuf 7.36.2 and the existing integrity-pinned SDK 1052.1 source at
`/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient`. Real sockets were
denied by macOS Seatbelt and an independent Python audit hook. The OS profile also
denied the real AlphaForge private-state directory, credential roots and keychains.
FakeSocket and fictional identities, amounts, leases and evidence roots were used.

- Frozen affected SDK/analyzer/runner/launcher matrix: **147 passed in 14.82s**.
  Log: `final-focused.log`.
- Independent extra adversarial cases: **15 passed in 1.41s**.
  Log: `final-adversarial.log`.
- Whole-checkout Ruff lint passed; Ruff format reported **347 files already
  formatted** at this review execution. `git diff --check` passed.
- Post-test SHA256 comparison confirmed all ten frozen files and the complete
  source inventory still matched the reviewed fingerprints.

The independent cases cover duplicate/invalid readiness, repeated end, post-end
updates, malformed portfolio with only a native proto callback, direct SDK and
helper refusal, complete native/projected callback retention, rejection after
either native or projected retention is deleted, DEBUG/result redaction, and
lease/generation/source/deadline/reentrant/wrong-account/wrong-profile failures.
The affected matrix additionally exercises exact true/false request bytes,
partial/failed unsubscribe, buffered tail, fresh isolated launcher main paths,
source-bound TTY denial, default-disabled selection and existing Summary behavior.

The first nested Seatbelt attempt was refused before execution; the same explicit
network/private-state-denied command then ran through approved outer execution.
No network-permitting test fallback was used. Initial exploratory tests had one
real helper finding and one reviewer test-name error (the official native end
callback is `accountDataEndProtoBuf`); the latter was corrected against the pinned
SDK and is not a product defect. Only final passing results above are acceptance
evidence.

## Reviewed boundary and remaining limits

The mode remains explicit and default-disabled. Exact account subscribe and
same-account unsubscribe have separate once-only operation receipts despite
sharing the pinned SDK method. Payload gates admit only handshake/start plus the
two exact protobuf writes. Scope/source/TTY/lease and timing controls remain on
the existing owner path. Native callbacks and their projections are retained and
compared by exact replay; projections do not double-count settlement observations.
Wrong/missing readiness, completion, scope or data remain findings, not cash
admission. Raw keys preserve ledger prefixes, currencies, BASE and segments.
Dates and future cumulative values are not interpreted as current cash.

Unsubscribe completion establishes a physical write, not a broker acknowledgment.
Physical fencing, reader termination and remaining ingress are checked separately;
unproven fencing does not release the lease. Diagnostic availability can coexist
with incomplete/conflicting fields, as explicitly documented. Every report denies
funding, execution and independent account authentication.

This review did not access real private evidence, BUY Slot, credentials or a real
Broker/TWS/action entry. The only retained-evidence input was the coordinator's
explicitly safe redacted findings document. No full-project audit, complete test
suite, external CI, live behavior, root-cause proof, current settlement timezone,
current usable cash, or future real-observation approval is claimed.


## GitHub delivery correspondence

Production source, tests and verification tools below match the original independent
review exactly. Subsequent edits are documentation-only delivery records. The
original manifest/patch hashes above refer to their historical frozen artifacts,
not to later documentation additions. Source inventory remains unchanged.

| Reviewed file | SHA256 |
| --- | --- |
| `src/alphaforge/ibkr/account_updates_diagnostics.py` | `79f2d35553e6e5e2832485056240fd1b53ece5dd6ee67695378b15a288601004` |
| `src/alphaforge/ibkr/cash_diagnostics.py` | `ffddd11d0453ea7378e283e032623f934ae4b70bd07a17d7b9897f104d6b0622` |
| `src/alphaforge/ibkr/cash_readonly.py` | `e17019fdd3aa7992009c294f2d99ed2284e4e41b765ca5b7dad36f8b5379ce01` |
| `tests/ibkr_cash_cli_harness.py` | `db7f63cc047e3c7866856853b74c6284cab7188536e447b2adf015d70dffb906` |
| `tests/test_ibkr_account_updates_diagnostics.py` | `44a5c3886be1f63ce17a3546dc3f1282900aab02bad69d39ce44404fc5a1e7b3` |
| `tests/test_ibkr_cash_readonly_wire.py` | `56b4e994ac643d36b163a5a8415b4749a584434e6abc5b3ae93cf950bdfe1553` |
| `tools/ibkr_cash_readonly_once.py` | `09cfc94ec50de1f6f1e66b599ba5d6b563c5d4a5d37d302f6d234a049a2b0e4e` |
| `tools/verify_ibkr_account_updates.py` | `9f05c32d09868d85fbc2d89a1ec1b52e9d03a5f2969a7dee7be4e390de3cd87e` |
