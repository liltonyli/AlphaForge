# Independent review of IBKR Paper SELL V1.0

## Scope and source identity

The development and independent review used separate GPT-6.2 Astra High threads. The independent reviewer examined the SELL admission contract, provenance joins, new SDK/Wire integration, current account and inventory, terminal consent, physical write guards, crash recovery and shared native result projection. The unchanged BUY financial core was outside this audit.

| Anchor | Value |
| --- | --- |
| Fetched main and independent worktree base | `c6d6304d322a08a78b0dcad82cfc59f1bf0c5ab6` |
| Reviewed production-source commit | `a9f437b01994939965d0926b438a12add4a1dd7f` |
| Reviewed protected source SHA-256 | `2da0034e95181ce73ecdc87db3b86f7c2c00a1024dee352b00da2246a70ff4ad` |
| Protected source inventory | 165 paths, including four additions and three modifications relative to 161 at main |
| SHA-256 of inventory JSON bytes | `dfa77e98228ec4912d660c3c05987c74a52cf3d8d68292d18a9d7bc4ed4a9938` |

The [machine-readable inventory](IBKR_PAPER_SELL_SOURCE.json) includes every content digest and the reviewed delta in Git blob IDs and modes. The Dashboard guard still validates its 147-file historical inventory and both original records. It also verifies the 161-file integration baseline, pins the new manifest, and compares HEAD, index and worktree against the reviewed SELL inventory. The final PR head and GitHub check run are recorded on the PR, allowing the verification record itself to be committed without a self-referential hash.

## Findings and directed fixes

| Independent finding | Correction and evidence |
| --- | --- |
| An order or position update could reach the kernel during a short write while the reader was blocked on the same I/O lock. | Each physical write rejects readable or exceptional socket state, a partial frame, queued or in-flight packets, session faults and Stop. A fake peer injects a byte after the first physical byte and the remainder is withheld. A remote event can still race a final local check. |
| Execution and status prices could disagree while both remained above the limit. A later valid status could also hide a contradictory earlier partial status. | Every distinct positive-fill status is checked against the corresponding cumulative execution prefix, last price and weighted average. The issuer checks cumulative execution averages independently, retains original events and classifies contradictions as CONFLICT. |
| Matching an execution and a send on the same calendar day admitted an execution earlier than the local write. | The verified BUY write begins within its approval. The Flex whole-second execution time must be compatible with that write under the Owner-confirmed synchronized New York reporting convention. |
| Private history copies could change after initial verification. | The original XML and quiescent BUY database bytes are pinned again before declaration and each physical write. Sidecars, replacement content or missing originals block the attempt. |
| A crash immediately after declaration could lose the raw sources underlying the approved inventory. | Before final consent, the slot commits the full admission wire/callback prefix. The review binds its digest. Each post-declaration decoded packet is journaled before projection. Incomplete receipt coverage remains possible across an abrupt process exit. |
| Inspection could read an active slot between SQLite transactions or accept duplicate or incompatible final evidence. | Inspection acquires the existing slot lock in shared nonblocking mode, rejects active writers and sidecars, verifies the approved wire prefix, exact outbound bytes/counts and the allowed journal transitions. The reported lifecycle is the stored native assessment. Inspection confers no recovery execution rights. |

The one-use storage fence also prevents exception cleanup from writing stale in-memory state after an ambiguous SQLite append. Stop, source expiry, quote expiry and the exact XNYS close remain in force at physical handoff. Crash tests on both sides of the declaration and fee/correction cases are run with synthetic private state.

## Final independent disposition

**GO for offline delivery and an open PR. Operational NO-GO for any Broker connection, order, retry or reservation release.** The independent reviewer returned this disposition on the protected source commit and digest above after directed re-review. The reviewer independently reproduced `--describe` and ran all three focused test files with the pinned official SDK in an isolated interpreter under the verifier's socket-denial hook. All **85 tests passed in 9.06 seconds**. The **23 deprecation warnings** came from the calendar dependency and the test harness's POSIX fork/PTY operations. The inspector-only run of eight tests is included in the 85.

The operating-system sandbox initially denied the controlling terminal. The final focused runs used a permitted pseudoterminal, temporary synthetic files, the pinned SDK and FakeSocket with socket creation still denied. They include a real controlling-TTY approval and denial, actual abrupt process exit and a synthetic fill delivered through the SDK. Development independently ran the same three files with **85 passes in 9.13 seconds**.

The auditor had no access to the private originals or running TWS during this review. The previously reported BUY execution, current account state, exclusive manual/API custody and permission for an actual SELL have separate evidence requirements. After disconnect, late events and fee finality remain unresolved until separately authorized observation.
