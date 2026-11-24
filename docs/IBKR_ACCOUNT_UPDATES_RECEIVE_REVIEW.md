# Independent Account Updates receive and cleanup review

Reviewed at 2026-11-23 04:24:33 UTC.

## Disposition and scope

**PASS for the frozen incremental software change; no unresolved review finding.**
This is not permission for another Broker connection, observation, retry, BUY,
settings change, or spending. Real repaired behavior remains unverified. The
historical first failure remains **INDETERMINATE**.

Candidate: `/private/tmp/alphaforge-account-updates-repair`.
Base: `bd2ef5ae1748ac4ea4345c5d83fc4136dc873e65`.
Review scope: Account Updates receive/backpressure/cleanup changes and affected
Cash Summary, generic wire, bootstrap, and I/O-ordering regressions. I read the
repository AGENTS.md and the base/current relevant implementation, reviewed the
final diff, and authored independent adversarial tests outside the candidate.
I did not edit candidate production code or tests, commit, or create a PR.

The eight changed source/test/tool files matched the development freeze manifest
before and after final execution. The protected source inventory digest also
remained identical:
`ae0b910d6e0074485b388b562653b68cb84485222fe9baf29b19281a88df1230`.
Documentation may subsequently be updated by the coordinator; it is outside
that source inventory. No approval of an unreviewed later code change is implied.

## Historical evidence limit

I read only the coordinator's redacted structural evidence at
`/private/tmp/alphaforge-account-updates-failure-evidence/redacted.json`
(SHA-256 `ed209b4b6f16446aab409d0ac4825c4834ef2567dd49fc021dacf7e7f5a051a8`).
I did not open the private original intent, approval, raw, result, account data,
BUY Slot, credentials, or .env files. I did not independently repeat the original
byte replay or original-file integrity checks; those results are coordinator
evidence, not my execution results. I checked the incident document's structural
claims against this redacted evidence. Process-snapshot and original-file claims
in that document are likewise not independently re-observed by this reviewer.

The evidence records 6,185 inbound bytes and 120 complete frames including the
handshake: 119 application frames, of which 112 are AccountValue and seven are
session/informational messages. The retained 38-frame application prefix exactly
matches the reported fixed-SDK replay, producing 76 native/classic callbacks plus
connectAck and connectionClosed. Whole-stream replay reports callback_mismatch.
This establishes incomplete callback correspondence, not the first fault.

The original generic wire_queue_rejected has no subtype, queue occupancy or
failure timestamp. The sorted problems array is not causal order. Queue capacity
failure is a plausible, synthetically reproducible design defect, but cannot be
promoted to a confirmed historical first failure. The byte queue limit was not
reached because the entire inbound stream is smaller than that limit. Two
successful physical closes do not establish reader join, empty ingress, or
unsubscribe completion. Complete cleanup remains unproven in the failed attempt.

## Implementation assessment and resolved finding

The queue still bounds queued packets to 64 and queued bytes to 262,144. One
already acquired packet can wait outside it; its Packet and raw trace provenance
remain retained on failure. Condition waits release the queue lock. Consumption
and close wake the producer; shutdown, session violation, lease/deadline checks
are performed again after capacity becomes available. No queue eviction or
price/data fabrication is introduced. Source identity reuse and mismatched data
are rejected. Public rejection diagnostics use a fixed whitelist, not arbitrary
exception/account text.

Close now attempts physical fencing, reader join, and residual assessment even
if an earlier stage raises. Socket fencing, successful reader join, native close,
and remaining ingress are reported separately. The existing composite cleanup
and ownership-release requirements remain conservative; unsubscribe acknowledgment
is still explicitly false because this protocol supplies none. The launcher
includes the new non-sensitive diagnostics in its output whitelist. Request
allowlists, subscription limits, financial interpretation and authorization are
unchanged by the delta.

During pre-freeze inspection I found a shared-verifier regression:
`verify_ibkr_bootstrap.py` still used the queue's removed `_lock` attribute. I
reported it to the coordinator without editing the candidate. Development
replaced this access with the locked residual snapshot and adapted its former
fail-fast overflow case to backpressure/deadline/shutdown behavior. The frozen
bootstrap verifier subsequently passed my independent execution.

## Final independent execution

All SDK runtime tests used Python 3.12.16 and the unchanged official SDK 1052.1
source at `/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient`.
`stage_sdk` checks the pinned SDK manifest and protobuf 7.36.2. SDK source digest:
`247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`.
Tests used synthetic fixtures/FakeSocket; no real Broker or listening server was
used. Each final SDK command ran with macOS `deny network*` and a Python socket
audit denial. The final OS profile additionally denies reads under both
`/Users/tonyli/Library/Application Support/AlphaForge` and
`/Users/tonyli/.local/share/alphaforge`, .aws, .ssh, Keychains, and .env paths.
The independent pytest runner also denies .env and Slot-path opens.

The developer later corrected its own profile description: its profile denied
network and `.local/share/alphaforge`, but did not cover the actual macOS
Application Support private-state root. My stricter final profile does not
retroactively establish that protection for the developer's earlier runs.

Commands below ran from the candidate directory. Logs and the independent
harness are retained under `/private/tmp/alphaforge-account-updates-repair-review/`.

```sh
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-account-updates-repair-review/deny.sb /private/tmp/alphaforge-account-updates-dev/.venv/bin/python -I /private/tmp/alphaforge-account-updates-repair-review/run_review.py /private/tmp/alphaforge-account-updates-repair-review/test_incremental.py tests/test_ibkr_account_updates_diagnostics.py tests/test_ibkr_cash_readonly_wire.py tests/test_ibkr_cash_diagnostics.py tests/test_ibkr_cash_readonly.py tests/test_ibkr_wire.py tests/test_ibkr_io_ordering.py
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-account-updates-repair-review/deny.sb /private/tmp/alphaforge-account-updates-dev/.venv/bin/python -I tools/verify_ibkr_bootstrap.py --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
/usr/bin/sandbox-exec -f /private/tmp/alphaforge-account-updates-repair-review/deny.sb /private/tmp/alphaforge-account-updates-dev/.venv/bin/python -I tools/verify_ibkr_wire.py --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
/private/tmp/alphaforge-account-updates-dev/.venv/bin/python -I -m ruff check .
/private/tmp/alphaforge-account-updates-dev/.venv/bin/python -I -m ruff format --check .
git diff --check
```

Actual final results:

| Verification | Observed result |
| --- | --- |
| Focused matrix plus independent cases and I/O ordering | 202 passed in 18.89s, exit 0 |
| Bootstrap fixed-SDK verifier | 20 tests in 1.427s, OK, exit 0 |
| Generic wire fixed-SDK verifier | 30 tests in 2.389s, OK, exit 0 |
| Ruff lint | All checks passed, exit 0 |
| Ruff format check | 349 files already formatted, exit 0 |
| git diff --check | No output, exit 0 |
| Before/after frozen fingerprints | Exact match, exit 0 |

The 202 pytest cases comprise the 187 affected candidate cases, three existing
I/O-ordering cases, and 12 independently authored cases. Those 12 cover blocked
producer close/fault/deadline retention; FIFO/source identity on capacity wakeup;
simultaneous capacity release and close/fault/deadline invalidation; duplicate
source rejection; and both Summary and Updates cleanup after native disconnect
exceptions or persistent physical-close failures. No full-suite or CI result is
claimed by this report.

Exploratory attempts are not counted as final verification: nested sandbox-exec
initially returned Operation not permitted, then an invocation lacking `-I` was
rejected by stage_sdk. An early independent injection changed SDK disconnect
before construction and yielded two test failures because construction stopped
before opening the fake transport; I corrected the test to inject at close.
The corrected initial eight-case run passed. Final tests above ran after freeze
with the stricter OS profile and all 12 independent cases.

## Frozen changed-file fingerprints

| File | SHA-256 |
| --- | --- |
| src/alphaforge/ibkr/wire.py | `831ccdc6076533de5b0c0ead27e5fd89473f7b63181f151cdc625938b5226e4c` |
| src/alphaforge/ibkr/cash_readonly.py | `3e4b25e0a8ed0801f8616dc9f74f78a9edc660f045012f44ccff41019da617ee` |
| tests/test_ibkr_account_updates_diagnostics.py | `48d1c3efe5f7b9f1956dcb879c5b1c1a2492191d6abd04264038492e3fd82646` |
| tests/test_ibkr_cash_readonly_wire.py | `0c1668e99271542a7686c653c638b6d2058d46aebe40867ad9d8b1567ee98e9f` |
| tests/test_ibkr_wire.py | `397a4c9463865ee0e77196ba5ead00beb63e9aafaf242d522c1c58ad639e41b8` |
| tools/ibkr_cash_readonly_once.py | `adbe1d1afdf6ab5923147eeae0c70d333cb344f7ae846271ba21aea0b1beb3d3` |
| tools/verify_ibkr_account_updates.py | `3cfc1d5c9c90960e8f52e8f9461fbfef3d2d67dfb04c56a329a79ad50629bc04` |
| tools/verify_ibkr_bootstrap.py | `ff75fb6b1a6e5e4c7bf91daaf848fd5861313941e507e0dda978fbc9fc505614` |

## External review artifact fingerprints

| Artifact | SHA-256 |
| --- | --- |
| run_review.py | `c4f234227100a691eba436a71a2f82564a9dd372839e3dac436746515ff501c4` |
| test_incremental.py | `e0b66938b2ed0d00492a9c8c0a48726b0b1a5ac4610bdfdf1739ffadb1d409dd` |
| deny.sb | `08b2658fe25c0aa2bf33f80c462ef0bfb8c2b260bd4f17374e4b43c8e46bd12b` |
| final-focused-and-adversarial.log | `4a9c32a95c594642ea807b8967b2c65aff5c0e31fd43bc10c719d2635a13f3e1` |
| final-bootstrap.log | `86649d716a9a94cecc7761259e2645ed575fc1ca8b370ec2823973a348d39731` |
| final-wire.log | `90c50c3b6774e60348b94ab6ce31a383d6a37ee24618084a9eb2ae7925201eaa` |
