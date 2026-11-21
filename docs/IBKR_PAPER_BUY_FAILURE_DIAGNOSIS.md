# Paper BUY consent and failure diagnosis

## Evidence and limits (2026-11-21)

This investigation did not run the execution CLI, connect to a Broker, change TWS,
or modify/delete historical state. The previous one-use authorization is spent.
The source baseline is merged commit `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`.
The existing Owner deployment and its uncommitted documentation remain unchanged.

The canonical OS-home `Library/Application Support/AlphaForge/PaperBuyV1`
directory now contains `slot.sqlite3` and its persistent `.lock` inode. The
database is 57,344 bytes, Owner-owned, mode 0600; the directory is mode 0700.
Slot WAL/SHM/rollback journal and native.sqlite3 (including its sidecars) are
absent. Earlier absence reports are historical and cannot authorize a new attempt.

The investigation read database bytes into an in-memory SQLite connection with
query_only enabled. No SQLite connection, application recovery API, or lease was
opened on the canonical file. SQLite integrity, repository schema/hash-chain
validation and journal-to-checkpoint projection passed. Source bytes were checked
unchanged after inspection; private hashes are retained outside Git.

Safe retained state:

- Created at 2026-11-20T20:46:43.892009+00:00.
- `transmission=NOT_SENT`, `status=CONFLICT`, `approval_consumed=false`,
  `broker_acknowledged=false`; principal 691.20 and fee reserve 5.00 remain retained.
- One BROKER journal entry records reception failure, 42 callback captures and
  26 wire records. No send declaration or admission review is recorded.
- `buy_receive_validation_failed` and `capture_failed=true` are retained.
- AccountSummary contains AvailableFunds, BuyingPower and TotalCashValue, but no
  SettledCash before AccountSummaryEnd. Offline projection of the retained classic
  callbacks reproduces `buy_summary_end` at AccountSummaryEnd. This replay does
  not execute the issuer or connect a transport.
- Recorded writes are API hello/startApi and account summary, positions,
  all-open-orders, contract-details and market-data requests. There is no recorded
  `placeOrder` write or order/fill acknowledgment. Native order journal is absent.

These are internally consistent local records, not independent Broker-side proof
that no order was ever received. The persisted `recovery_only=false` is the
original live checkpoint field, not permission to resume: the existing-file gate
always refuses a new attempt and recovery reports execution unauthorized.

## Three failure phases

| Phase | Supported conclusion | Unresolved detail |
| --- | --- | --- |
| Initial ACCEPT PAPER PREMISES stop | Deployed code grants exactly 10 seconds and requires exact ASCII phrase plus Enter. It occurs before lease, Slot and connection. | No retained timed input transcript identifies timeout versus mismatched phrase, EOF, interruption or terminal failure for this particular run. Root cause is INDETERMINATE. |
| Later recorded acquisition failure | The retained Slot proves one run passed both preliminary consents and reached acquisition. Missing SettledCash reproduces `buy_summary_end`; this root cause is CONFIRMED. | Generic historical output cannot reliably associate the journal with each reported invocation. The upstream reason for missing SettledCash is not established. |
| Further invocation after Slot creation | With prior preflight checks passing, existing code rejects before TTY/SDK with `buy_existing_slot_recovery_required`. Current state satisfies this gate. | Without per-invocation logs, this cannot be assigned as the proven cause of every later generic stop. Earlier interpreter, source, Proposal, permission or SDK checks can also fail. |

The original top-level catch discarded all exception reasons, so identical
`Paper BUY stopped` output cannot distinguish these phases.

Current offline checks passed for the private Proposal schema and requested SPY
one-share LMT/DAY scope, 691.20 limit, 5.00 fee reserve and 2000.00 maximum risk.
The deployed source digest is
`d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063`, matching the
Slot binding. No protected source drift from baseline was found. Isolated Python
3.12.16, protobuf 7.36.2, and pinned SDK source staging/runtime 1052.1 passed under
socket denial. Proposal/private-directory permissions passed existing validators.
Proposal client ID matches the Slot; the retained lease inode exists, with no open
process reported by the local lsof snapshot. This is not global client availability
or evidence of historical permissions. No account, client value, private Proposal
or raw callback/wire payload is published here.

## Minimal change

The premises prompt now allows 60 seconds and explicitly tells the Owner to press
Enter. Premise observation time is still sampled after successful consent and
before acquisition; the change cannot extend the age of subsequently acquired
cash or quotes. The final order approval remains 20 seconds, with the existing
10-second issued approval and cash/quote expiry clipping unchanged.

Errors now identify a fixed stage and allowlisted code without printing arbitrary
exception text, paths, account data or evidence. For example:

```text
Paper BUY stopped; stage=PREMISES_CONSENT code=operator_approval_expired; preserve slot and native evidence; never retry.
Paper BUY stopped; stage=PREMISES_CONSENT code=buy_premises_denied; preserve slot and native evidence; never retry.
Paper BUY stopped; stage=ACQUISITION code=buy_summary_end; preserve slot and native evidence; never retry.
Paper BUY stopped; stage=PREFLIGHT code=buy_existing_slot_recovery_required; preserve slot and native evidence; never retry.
```

Unknown failures retain a fixed `unexpected_failure` code. Diagnostics add no
retry, approval step or execution authority. Existing risk, Kill Switch, cash,
reservation, final exact approval, persistence and unknown-send behavior remain.
Missing SettledCash continues to fail closed; no other balance substitutes for it.

Candidate protected source digest:
`d36991086afde035873855fe5b1f8bf168b6692cf2f34b45aa5e4bbff7cca346`.
This candidate is not installed or approved for a real connection.

## Minimum next Owner actions

There is no safe next BUY invocation under the present V1 state. Preserve the
existing Slot and evidence. The Owner can inspect historical/current Paper TWS
orders and executions manually without changing settings or submitting an order.
Missing required cash evidence must be resolved through separately authorized
diagnosis; this patch does not establish why the Broker omitted it.

V1 provides no supported Slot retirement/rearm operation. A new source/deployment
approval or a longer prompt does not bypass that blocker. Any future execution
requires a separately reviewed resolution of existing state and the cash-evidence
blocker, followed by fresh one-use Owner authorization and the existing consent
steps. Do not delete/rename/reset the Slot, change clients/worktrees to bypass it,
reuse the spent authorization, or retry the current command.

## Verification

See `IBKR_PAPER_BUY_CONSENT_AUDIT.md` for independent Astra High scope and exact
reviewed file fingerprints. Actual final test and delivery results are recorded
in `PROGRESS.md`; no Broker execution success is claimed.
