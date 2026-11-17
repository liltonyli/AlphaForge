# Real IBKR Paper Read-Only Connection Gap Matrix

Architecture/preparation only. No real TWS issuer is enabled and no Broker
connection is attempted. This matrix is based on repository contracts inspected
at base `592ad985e05994b2ef5647658755659937fd7c1b`, not observation of a currently
running TWS, account, installed settings or live server. Software consistency and
synthetic SDK tests are not independent authentication or operator permission.

| Area | Reusable H1/M2/native component | Required real evidence / external test / approval | Current disposition |
| --- | --- | --- | --- |
| TWS process and endpoint | Runtime/activation plan, explicit one-attempt boundaries, controlled cleanup | Independently identify actual process, executable/build, host/port, session, startup and Paper endpoint; exclude stale/unrelated process | No current real-process evidence; BLOCKED |
| Account/session identity | Native managed-account callbacks, H1 account/configuration claims, M2 binding validators | Authenticated association of actual Paper account, session, clientId, owner/lease and instance; declared DU label or local UUID mapping is insufficient | No trusted real identity proof; BLOCKED |
| Read-Only settings | H1 source capture/configuration schema, evidence/readback/real-gate assessments | Fresh exact-session evidence that Read-Only API is ON and actual automatic resubmission behavior is disabled as required; independently verify UI/source provenance and invalidation | No current settings evidence; BLOCKED |
| Trusted issuer | Existing permanently fail-closed real gates and explicit synthetic issuers | Separately accepted issuer/authentication contract and operator authority, with binding, expiration, replay prevention and revocation; no fabricated issuer from report JSON | Real issuer remains disabled; BLOCKED |
| Operator authorization | Existing exact-content one-time synthetic consent patterns | Explicit authorization for a bounded real **read-only** attempt, exact host/process/account/session/scope and cleanup plan; separate from funding/order permission | Not supplied; BLOCKED |
| SDK/TWS/server compatibility | Manifest-pinned official SDK 1052.1 staging, Classic raw/callback correspondence, paired Protobuf, fake wire verifiers | Record actual running TWS build, SDK source/version/hash, negotiated server version and supported schema; test the exact real combination under separately approved conditions | Offline pinned SDK is reusable; current live compatibility unverified |
| Connection scope | Existing bounded activation/bootstrap/runtime boundaries | Controlled connect/handshake/read-only scope, one attempt, bounded clocks/bytes/events, no retry/reconnect/resubmission and no order/cancel methods; test every failure point | Synthetic behavior reusable; external controlled test missing |
| Local ownership | Runtime per-client lease, canonical paths, original registration and private evidence root | Actual canonical owner and exclusive cooperating process; trusted monotonic registration if clone/rollback protection is required | Local-only; cannot fence another host/client/account-wide activity |
| Original source retention | Native captures, source hashes, receipts, UTC acquisition, limits, policy, request/generation, SDK replay context | Preserve original real source and independent acquisition provenance, privacy/retention ownership and full-frame provenance where required | Existing bytes/hashes prove internal correspondence, not a Broker origin |
| History completeness | Native query lifecycle and execution/commission association | Authenticated account-wide open/completed orders, executions, corrections, commissions and external activity over exact bounds; account for missing/delayed history | API-client scope and End markers insufficient; BLOCKED |
| Freshness and clocks | Original acquisition anchors, UTC/monotonic comparison and expiry checks | Trusted acquisition/evaluation clock evidence, rollback detection and approved expiry/invalidation behavior for real session | Local clocks/claims are not independent time attestation |
| Cleanup | Existing bounded close/lease release and evidence retention patterns | Real disconnect/reader shutdown, no lingering callbacks/thread/socket, retained failure evidence, no automatic reacquire; operator-reviewed failure/timeout tests | No external cleanup proof |
| Crash recovery | M4 canonical replay, native journal recovery, Module 6 offline assessment | Accepted real operational recovery contract, durable Stop evidence, authenticated unknown-send reconciliation, trusted owner registration and independent recovery authorization | Assessment cannot restore execution; BLOCKED |
| Funding/inventory/fees | M1–M5 diagnostic consistency and conservative reservation checks | Independently accepted D2/D4 financial evidence, inventory ownership/settlement, exhaustive fee/finality and reservation-release authority | Remains outside read-only connection approval; NO-GO |

Minimum next decision is a separately reviewed and explicitly authorized real
read-only operational contract with a trusted issuer and current evidence for the
actual TWS/process/account/settings/version tuple. That decision must precede a
controlled connection test. This module does not supply it. Even successful future
read-only tests would not authorize funding admission, Paper orders, Live Trading,
SELL from observed BUY fills, reservation release or automatic crash recovery.
