# Reusable IBKR Paper execution V1

V1 executes one Owner-reviewed SPY share per foreground call against an in-memory
Paper peer. The transport has no real socket factory. Each register represents one
isolated synthetic account history. An enrollment at a different path creates a
different simulation. A second path cannot establish a clean operational account.

## Using the module offline

Use the isolated verifier from a reviewed checkout. It validates the 235 official SDK
source files, Python 3.12.16 and protobuf 7.36.2 and denies Python socket operations
before importing the SDK. The tests supply synthetic statements, positions, order
and fee callbacks and temporary private directories. The controlling-terminal case
uses a local PTY. No production inputs are needed.

```sh
.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source "$HOME/Applications/TWS API 1052.01/source/pythonclient" \
  tests/test_ibkr_reusable_execution.py
```

The example in `test_buy_sell_buy_with_restart` opens the same register three times.
A caller uses `paper_execution_register.enroll_synthetic` once with an explicit
Paper account, client ID, prior API order-ID floor and opening cash/share obligations.
A new private directory is required. `paper_execution.run_order` takes that root,
the staged SDK, an OperatorTerminal, a fresh FakeSocket, side, exact limit, fee
allowance, approved source digest and one-use SessionStop. It returns the session,
order reference, evidence status and register phase. Call `stop.stop()` to fence
further writes. A separate call and two fresh terminal answers are required for
each order. There is no batch issuer or order loop.

## Persistence and recovery

| Durable phase | Effect on a later order |
| --- | --- |
| ALLOCATED | The register owns fresh session and order-reference UUIDs. Interruption around directory creation permits explicit retirement only with matching empty evidence. |
| CLAIMED | One cash/fee or share/fee claim excludes another session. Recovery requires an intact pre-send prefix, absence of the declaration marker and an exact TTY retirement phrase. |
| POTENTIALLY_SENT | API order ID, approval digest and UNKNOWN are durable before SDK handoff. Zero bytes, short writes, Stop, process loss, rejection, incomplete fills or fees all keep the claim frozen. |
| ARCHIVED | A complete local order frame, reconciled native executions, consistent terminal status and associated fees were observed. The prior identity and evidence stay consumed in the register. |
| RETIRED_NOT_SENT | The original identity stays in history. A future claim repeats acquisition, risk and both terminal reviews. |

The lifetime register lock covers acquisition through archive. Each order gets a
private attempt journal and, when an identified native stream exists, its own native
SQLite journal. The declaration marker is exclusively created and synced before
both SQLite declarations and the first physical write. The FramedConnection guard
checks each physical chunk under ordered I/O. It checks Stop, lease, source,
register/attempt revisions, archived evidence, ingress, RTH and the approval
deadline. A crash between commits can freeze the session even if nothing was sent.

Use `inspect_register` after restart with the enrolled account and client ID.
It replays the register events, compares the typed checkpoint and checks archived
artifact hashes. A conflicting marker, damaged state, unrecognized directory or
changed archive blocks admission. `retire_presend` takes an OperatorTerminal and
consumes only the evidenced pre-declaration claim. An active UNKNOWN has no retry,
release or import operation. Preserve all files when inspection rejects the state.

## Funding, inventory and native evidence

Both sides use the existing native SDK capture and bounded acquisition windows for
managed account, positions, all open orders, contract and current bid/ask.
The register admits a BUY from flat and a SELL of exactly one tracked share.
The current broker snapshot must independently agree. An existing share hold
blocks a SELL. Each BUY checks both USD AvailableFunds and TotalCashValue under
the existing Functional Acceptance premises. Each SELL checks USD AvailableFunds
and its fee allowance. The shared risk projection uses capped planning capacity.
Settlement, financing and strict SettledCash coverage remain unverified.

The register uses a conservative, non-revolving USD 2,000 ceiling, including its
opening obligations. Each archived BUY continues to consume its full limit and
fee allowance. An archived SELL consumes its fee allowance and the tracked share.
Sale proceeds grant zero additional capacity. A cent-denominated SPY limit avoids
fractional-cent accumulation in retained claims. Budget exhaustion stops the run.
A fee allowance represents a planning claim. Later fee corrections remain possible.

Local archive requires one complete approved outgoing frame, a matching permId and
unique execution IDs, cumulative shares and prices consistent with the independent
Filled status, and associated USD fees within the allowance. Native reconciliation
deduplicates identical observations. Missing evidence or conflicting identities
cannot unlock the register. The bounded observation window cannot establish global
history or final fees. A new order always needs a fresh acquisition and Owner
approval after archiving. The historical PR #89 post-fill verifier continues to
emit detached findings. Neither a MATCHED finding nor a Flex statement is an input
to the new admission or recovery API.

## Operational admission remains closed

The first BUY and SELL journals, enrollment, historical CONFLICT, detached MATCHED
and their original holds have separate custody. This implementation never loads,
rewrites, migrates or releases them. Operational use needs independently verified
read-only historical evidence, a complete inventory of retained obligations and a
reviewed account-bound enrollment that excludes parallel roots and old launchers.
Preserve the historical checkout with its original source/deployment hashes.
Source approval for a previous binary cannot transfer to this worktree.

Before connecting real Paper TWS, the Owner would also need a separately reviewed
canonical deployment and real-transport admission, approved executable and source
pins, verified current Paper login/loopback client and settings, exclusive custody
of manual, mobile and other API clients, a synchronized clock, a tested Stop and
explicit authorization for that connection and order. Strict financial or Live
use requires its own financial validation and authority.

A single Mac and cooperative locks cannot detect restoration of a complete earlier
history, establish broker-wide exclusion or atomically commit SQLite and broker
state. Another client can change inventory or pending orders between observation
and dispatch. Local checksums and fsync protect the recorded history within those
limits. A restored or uncertain history must stay frozen pending Owner investigation.
