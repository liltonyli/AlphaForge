# Paper Functional Acceptance V1

Status: default disabled, offline implementation and synthetic acceptance only.
No real connection, order, Canonical Slot change, TWS setting change, paid service,
or live trading is authorized by this document or by passing software tests.
Development budget remains USD 300 over 12 weeks with zero spending authorized;
the separate Paper experimental exposure ceiling is USD 2,000.

## Purpose and scope

The explicit `paper-functional-acceptance-v1` profile exercises the existing
Paper BUY pipeline with native current capacity fields when the strict profile's
native SettledCash evidence is unavailable. It is not a second execution engine
and it does not pass or relax the strict financial contract. The existing strict
profile remains the default and still requires its original native fields and
premises. There is no fallback from strict to functional after a failed attempt.

Functional scope is exactly SPY conId 756733, STK, USD, SMART/ARCA, one share,
BUY LMT/DAY, `outsideRth=False`, positive limit and fee reserve, maximum risk at
most USD 2,000. The managedAccounts callback must match the exact DU/DUR Paper
account under the existing fixed local Paper endpoint and Owner's current Paper
TWS attestation. The account-name convention alone is not broker authentication;
the trusted local TWS/SDK boundary and Owner verification remain required.
No live account/endpoint permission exists. XNYS [open, close) is checked at
functional runtime entry, review and approval revalidation, including the
physical send authorization hook. Holidays, early closes and DST are covered.
The calendar is a local schedule, not a promise that the exchange will fill an
order or a feed for unscheduled market halts.

## Financial meaning

[IBKR's account-summary documentation](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary)
describes TotalCashValue as trade-time cash including futures PNL and
AvailableFunds as funds available for trading. [IBKR's Available Funds FAQ](https://www.interactivebrokers.com/support/faq/content/difference-between-available-funds-buying-49267121)
explains securities AvailableFunds as EquityWithLoanValue minus InitialMarginReq;
it may therefore reflect financing capacity. [IBKR's cash-up-front FAQ](https://www.interactivebrokers.com/support/faq/content/cash-up-front-restriction-affect-711831329)
explicitly says TotalCashValue includes settled and unsettled cash. Sources were
reviewed on 2026-11-23.

The profile requests exactly native `AvailableFunds,TotalCashValue`. Each must
arrive once, for the expected account/request, in USD, finite and strictly
positive, followed by accountSummaryEnd. It never requests, fabricates,
renames, fills or substitutes a value for SettledCash. BuyingPower does not
increase the budget. Complete current positions and all-open-orders streams
must contain no position or open order; the current snapshot does not prove
absence of historical or unreported activity.

The conservative capacity check is:

```
capacity = floor_cent(min(AvailableFunds, TotalCashValue, maximum_risk, 2000))
planned_debit = ceil_cent(one_share_limit + positive_fee_reserve)
planned_debit + ceil_cent(known_obligations) + ceil_cent(retained_reservations)
    <= capacity
```

Current native positive capacity is required evidence for this limited planning
check, not proof of settled purchasing power or debt-free financing. Evidence
must be complete, account/session-bound and younger than 60 seconds; the quote
must be current and younger than 30 seconds. Owner premises include no other
activity, obligations or financing, but remain attestations, not broker proof.
The fee reserve is not a guaranteed broker fee cap. Observed fees above the
reserve or fills above the limit produce CONFLICT and retain reservations.

Every functional review, recovery result and successful launcher result states:

- `financial_profile: paper-functional-acceptance-v1`
- `settlement_status: NOT_VERIFIED`
- `financing_status: NOT_VERIFIED`
- `strict_contract_pass: false`

D2/D4 remain INDETERMINATE. A FILLED_OBSERVED result means only the scoped native
execution/fee evidence was observed. It proves neither the strict financial
contract nor live applicability. The pure cash assessment itself grants no
funding or execution authority.

## Owner entry and immutable history

The existing `tools/ibkr_paper_buy_workflow.py` remains inert without an action.
The functional selector is `--paper-functional-acceptance` and is valid only
with the existing `--execute-successor` action. Merely supplying a flag, source
hash or imported document is not consent. The same isolated pinned Python,
source digest, SDK staging, controlling TTY, client lease and canonical database
workflow apply. The functional runtime rejects an alternate root and rejects
fresh-slot mode before lease/transport acquisition. No new database, worktree,
client ID, launcher or environment variable authorizes bypass of old history.

Follow [the Owner workflow](IBKR_PAPER_BUY_OWNER_WORKFLOW_V1.md) and
[history compatibility](IBKR_PAPER_BUY_HISTORY_COMPATIBILITY.md). An occupied old
Slot must first qualify for separately authorized offline pre-send closure. The
default strict history policy still requires original complete Broker history.
The explicit [local recovery policy](IBKR_PAPER_LOCAL_RECOVERY_DECISION.md) adds
a distinct, narrower alternative under verified local provenance and custody;
it never passes the strict history policy and permits only this functional profile.
Both require separate exact controlling-TTY Owner closure approval.
Closure never authorizes execution. Only a fresh successor in that
same journal can select the functional profile, obtain new terms, fresh
connection/premises consent, and finally approve the exact funds/quote/order
review. The profile is frozen in the successor header and final approval digest;
replay rejects changed profile/scope claims. The original header and history
prefix remain intact.

The existing Stop arbitration, official SDK encoder, durable send declaration,
SQLite state and native evidence journal/reconciliation are shared. After the
canonical successor claim, a failure consumes that attempt even before dispatch. POTENTIALLY_SENT/UNKNOWN
is never retried or resent; reservations remain held on unknown, conflict,
partial, rejection and observed fills. Crash recovery is read-only and does not
issue execution authority. No automatic exit or SELL is provided.

## Frozen candidate entry (future independent authorization required)

The candidate source inventory is
`95866b6001c42b69d8c99f3b62db6768ebf9e860d25be17fa276cb5d231fc9f1`.
This is a source pin, not Owner approval. The following describe command is inert
and must print that exact value; a mismatch requires a new independent review,
not automatic replacement of the approved digest:

```sh
.venv/bin/python -I -B tools/ibkr_paper_buy_workflow.py --describe
```

Only after the original canonical history has been separately resolved through
the existing workflow, and after new independent authorization for a real Paper
connection/order, the explicit functional entry for this candidate would be:

```sh
.venv/bin/python -I -B tools/ibkr_paper_buy_workflow.py --execute-successor \
  --paper-functional-acceptance \
  --approved-source-sha256 95866b6001c42b69d8c99f3b62db6768ebf9e860d25be17fa276cb5d231fc9f1
```

This command was not executed against real state. It still requires all fresh
TTY decisions and does not close old history. The #80 digest shown in historical
Owner-workflow examples belongs to that older source and must not be used as an
approval for this candidate. No command substitution or auto-computed approval
hash is provided. Failures intentionally retain the workflow's generic safe
message; preserve the journal for offline review instead of treating a generic
failure as permission to retry or running another cash diagnostic.

## Present external blockers

The historical-report requirements below describe the default strict recovery
route. The distinct local policy instead requires its exact supported original
deployment, complete retained failure, a preserved prior Slot checksum and the
Owner's personally verified provenance/custody facts. This development task does
not establish present real-Slot eligibility under either policy. A local closure
would still leave Broker-global history NOT_VERIFIED and require entirely new
successor authorization/current evidence.

No actual Broker orders/executions originals were supplied for this task, no
real Slot was closed, and no real process/lease eligibility was tested. The
previously documented #80 observation (not freshly inspected here) requires
history coverage starting no later than 2026-11-20T20:46:43.892009Z and ending
after 2026-11-20T20:46:44.203684Z. Complete Nov 20 coverage with an explicit time
zone is preferable. Account-wide history must include all clients and manual
activity, all order states, executions/corrections/allocations and every page;
a current open-orders view is insufficient. See the history compatibility
checklist for original-material scope and source references.

Owner closure approval and new independent authorization for any real
network/order action remain absent. This implementation does not obtain them.

## Reproducible offline verification

Use the committed uv.lock, Python 3.12.16 and the locally pinned official SDK:

```sh
uv sync --locked
uv run pytest -q tests/test_ibkr_paper_buy_financial.py tests/test_ibkr_paper_buy.py
.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient' \
  tests/test_ibkr_paper_functional_acceptance.py \
  tests/test_ibkr_paper_buy_workflow.py \
  tests/test_ibkr_paper_buy_wire.py \
  tests/test_ibkr_paper_buy_presend.py
uv run ruff check .
uv run ruff format --check .
```

The SDK verifier installs process-wide socket audit denial and uses FakeSocket.
The PTY test worker is a separate synthetic harness: it substitutes a temporary
canonical root and a synthetic RTH clock, then exercises the actual source-pinned
launcher, controlling terminal and official encoder in fresh processes. Production
has no synthetic-root, fake-transport or imported-approval option. Real XNYS
calendar boundary behavior is tested separately using explicit timestamps.
No real account capacity, live fill quality or broker history is inferred from
these tests. Exact executed results are recorded in PROGRESS.md and the
independent incremental audit, not promised in advance here.
