# Historical Slot compatibility and required external evidence

The requirements below remain the default strict historical policy. The explicit
[Paper local pre-send recovery policy](IBKR_PAPER_LOCAL_RECOVERY_DECISION.md)
provides a separately reviewed alternative only for its exact supported original
failure, trusted provenance/custody and functional-only successor. It does not
establish Broker-global history, pass this strict policy, or authorize actual
closure/execution. Historical inspection findings below are preserved.

## Read-only compatibility investigation, 2026-11-21

The coordinating investigator read the existing canonical SQLite file as bytes,
checked its retained baseline SHA256, and deserialized it into an in-memory
SQLite connection with `query_only=ON`. The original database was never opened
through SQLite, StateStore, recovery, assessment or closure APIs. No original
lock was acquired. Network was denied by both Python's socket audit hook and
the macOS sandbox. The private evidence was not shared with development or
independent review agents and is not committed to this repository.

The complete nine-file canonical inventory retained exactly the same content
SHA256, mtime, permissions and inode before and after the check. No SQLite
WAL/SHM/journal or native database/lock/sidecar was present or created.

Actual findings against the pre-extension verifier at
`51c53bb49b4ba1758770d8819c68ac2d072acaf1`:

| Condition | Observation |
| --- | --- |
| Schema, journal chain, materialization and checkpoint projection | PASS |
| Runtime binding and exact original reservation/initial state | PASS |
| Journal | One BROKER acquisition-failure entry |
| Transmission/status | NOT_SENT / CONFLICT |
| Approval consumed, order ID, Broker acknowledgment, send declaration | Absent/false |
| Native evidence files and sidecars | Absent |
| Retained capture | 26 wire records and 42 callbacks |
| Exact fixed-SDK legacy-failure replay, including causal timing | PASS |
| Real process/client lease eligibility | NOT TESTED; no original lock acquired |
| Required external Broker orders/executions history | NOT SUPPLIED |
| Owner authority to close the real Slot | NOT GRANTED |

The original history format is supported without changing or retrospectively
sealing the old evidence, or weakening the local verifier. These findings are
not complete closure eligibility or proof of Broker non-receipt. All conditions
must be revalidated by the eventual approved operator workflow under its locks.

After the operational-entry increment was frozen, the coordinator repeated the
same in-memory validation using that increment's source inventory
`df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059`.
Every result above remained the same, including exact legacy replay PASS and
the unchanged nine-file inventory. No real assessment/closure workflow, process
lease test or approval was performed. This compatibility investigation is separate
from the independent review, whose tests use only synthetic evidence.

## Exact historical interval and identity

The retained local interval starts at `2026-11-20T20:46:43.892009Z`; historical
coverage must begin no later than that time. The conservative retained teardown
bound is `2026-11-20T20:46:44.203684Z`; coverage must end strictly after it.
This is a local evidence clock bound, not an independently authenticated Broker
clock. Prefer the complete November 20 Paper account daily history, with its
timezone stated and correctly converted, rather than a fractional-second filter.

Use the exact Paper account bound in the old Slot. The operator entry derives
that binding from the validated header, not a newly typed replacement account.
Do not restrict reports to the historical client ID, SPY, a BUY side, one UI
session, currently open orders or one API application. Coverage must include
every client and manual activity, all historical order states including rejected,
cancelled and expired orders, executions, corrections and allocations. An empty
current open-order view cannot establish this history. Any relevant activity,
missing pages, unresolved filter or gap blocks this narrow zero-activity path.

## Obtaining the material: Owner action only, not performed here

The following official documentation was checked on 2026-11-21. No portal login,
TWS interaction, export, Broker query, support message or settings change was
performed by this task.

1. **Orders and order events:** in the already verified Paper TWS, use Account
   > Audit Trail, select November 20 and Expanded, then preserve the complete
   original report and every page in a separate private evidence folder. The
   [official Audit Trail guide](https://www.ibkrguides.com/traderworkstation/audit-trails.htm)
   describes a five-day lookback and weekly overwriting of daily files. Preserve
   a separate copy of the original report; never move or rename the Canonical
   Slot or its history. If no audit report was recorded, do not enable a setting
   and pretend it reconstructs the past.
2. **Executions:** use the Paper TWS Trade Log > File > Export Previous Day's
   Reports, choose the required day and retain the full exported report, including
   identifiers and original timezone. The
   [official Trade Log guide](https://www.ibkrguides.com/traderworkstation/trade-log.htm)
   documents the export. Also obtain the Paper account daily Activity statement
   through Client Portal's Paper login > Performance & Reports > Statements >
   Activity, for November 20, preserving the original report. The
   [official Paper statement instructions](https://www.interactivebrokers.com/support/faq/content/download-paper-account-activity-statements-83248035)
   describe this route. A statement of executions alone does not establish the
   absence of rejected or cancelled orders.
3. **Check scope personally:** inspect account, timezone, date coverage, filters,
   page inventory and inclusion of every client/manual order plus corrections
   and allocations. These documents are possible evidence sources, not a claim
   that every TWS session or report automatically has account-global coverage.
   The operator must resolve missing scope with complete Broker-provided history
   or an IBKR explanation before affirming the review. Missing or inaccessible
   material keeps closure BLOCKED; do not invent an empty page or review manifest.

The [Completed Orders FAQ](https://www.interactivebrokers.com/support/faq/content/find-completed-orders-tws-1577191661)
describes seven-day completed/cancelled history while All/Live views remain
current-day. That UI view alone is not the required full evidence package.
Likewise, [reqCompletedOrders](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/completed-orders)
is documented for a given day's completed orders, and
[execution requests](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/execution-details)
default to since midnight and have lookback restrictions. This task does not add
either request or change TWS history settings. No paid archival retrieval is
authorized.

File hashes and automatically generated page inventories bind the reviewed
original bytes; they do not authenticate Broker origin, prove completeness or
replace the fresh Owner review. The current real Slot remains BLOCKED because
the necessary external material and separate closure authorization are absent.

## Functional acceptance does not resolve historical occupancy

The optional [Paper Functional Acceptance V1](IBKR_PAPER_FUNCTIONAL_ACCEPTANCE_V1.md)
profile uses the existing canonical successor only after this same pre-send
closure workflow. A different financial profile, launcher, checkout, client ID
or database is not a replacement for original Broker history and Owner closure
approval. No actual original Broker reports or real closure were supplied by
its offline implementation task; its tests use explicitly synthetic history.
