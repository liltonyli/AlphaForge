# Default-disabled Paper BUY owner workflow V1

The existing entry also supports the separately identified, default-off
[Paper local pre-send recovery policy](IBKR_PAPER_LOCAL_RECOVERY_DECISION.md).
Its explicit selector is limited to assessment/closure and requires a prior
preserved Slot checksum plus new controlling-TTY provenance/custody consent.
It allows only a separately authorized functional successor in the same journal;
the original full-history policy below remains the default, without fallback.

Historical source-pin notice: the `df803a...` action examples below document the
#80 implementation. They are not executable approval instructions for the
functional candidate. See [the frozen functional candidate entry](IBKR_PAPER_FUNCTIONAL_ACCEPTANCE_V1.md#frozen-candidate-entry-future-independent-authorization-required)
for its distinct source pin and still-unmet authorization/history conditions.


This increment connects the independently reviewed offline resolution candidate
to the existing one-use BUY issuer. It does not authorize a real resolution,
connection, order, deployment, TWS change or retry. All development verification
uses synthetic files, FakeSocket and network denial. The historical candidate
audit remains valid only for its original scope; this increment needs its own
independent review and Owner deployment/runtime acceptance.

## What is automated and what the Owner decides

The launcher uses the fixed OS-account canonical Slot, pinned local SDK default,
automatic source inventory, exact existing account/client/contract metadata,
new random session/key/approval nonces, and an automatically generated history
manifest. No JSON editing, hand-computed hash, identity construction, client
switch, Slot replacement or manual journal work is required. The delivered
commands pin the separately reviewed source digest; a missing or different pin
rejects before any private-state access or terminal prompt.

The Owner supplies original historical orders and executions documents and
personally checks all documents/pages, account, actual timezone, entire required
interval, all clients/manual activity, all statuses/corrections, and absence of
orders/executions. No report type is assumed to prove all of that automatically.
The Owner then supplies **fresh** limit, fee reserve and maximum-risk decisions
for the same one-share instrument. No historical limit or approval is reused.
USD 2,000 remains the research-capital ceiling; USD 300 development budget is
separate and zero spending remains authorized.

Read [the history compatibility and acquisition notes](IBKR_PAPER_BUY_HISTORY_COMPATIBILITY.md).
The coordinating agent verified the actual retained legacy shape through an
in-memory image without StateStore/lease access. This development agent did not
read the actual Slot or private evidence. The local legacy verifier needs no
relaxation. Actual Broker history and Owner authorization remain external gates.

## Commands for the reviewed checkout

These commands describe a future, separately authorized Owner operation. They
were not executed against real state during development. The checkout and pinned
Python environment must first be accepted for deployment. Source changes require
a newly reviewed digest; never replace the pin with an automatically recomputed
value to get past a failure.

```sh
cd /private/tmp/alphaforge-buy-presend-resolution
.venv/bin/python -I -B tools/ibkr_paper_buy_workflow.py --describe
```

Default/describe is inert: no canonical Slot/history read, lock creation, SDK
staging, TTY or network. It prints DISABLED and the repository source digest.
The source pin for this frozen candidate is:
`df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059`.

Save the supplied original exports outside Git, in a private directory (0700),
with each original file 0600. For example, a one-time preparation can copy the
Owner-selected exports with `install -m 600` into `$HOME/AlphaForgePaperHistory`.
The two source paths are genuine missing user inputs, not generated metadata.
The following assumes they are named `orders.pdf` and `executions.csv`; their
extensions are not interpreted as proof of format or completeness. Repeat a
history flag for each additional original document, in document order.

```sh
.venv/bin/python -I -B tools/ibkr_paper_buy_workflow.py --assess-presend \
  --approved-source-sha256 df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059 \
  --orders-history "$HOME/AlphaForgePaperHistory/orders.pdf" \
  --executions-history "$HOME/AlphaForgePaperHistory/executions.csv" \
  --history-start 2026-11-20T20:46:00Z --history-end 2026-11-20T20:47:00Z
```

This is a conservative required interval for the known historical attempt.
Putting it in the command does **not** certify that the originals cover it.
The Owner must verify their actual timezones and complete coverage. Missing or
uncertain historical scope remains BLOCKED. Assessment only returns
READY_FOR_OWNER_REVIEW or BLOCKED; it writes no resolution and does not approve
the proposed statements. Import has no approval/premises field. Original sources
are bounded to 32 documents, 1 MiB each and 8 MiB total; oversize input rejects
without truncation. Soft links, hard links and non-private inputs reject.

To perform only the separately authorized offline closure:

```sh
.venv/bin/python -I -B tools/ibkr_paper_buy_workflow.py --resolve-presend \
  --approved-source-sha256 df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059 \
  --orders-history "$HOME/AlphaForgePaperHistory/orders.pdf" \
  --executions-history "$HOME/AlphaForgePaperHistory/executions.csv" \
  --history-start 2026-11-20T20:46:00Z --history-end 2026-11-20T20:47:00Z
```

The controlling terminal displays exact account, interval, original source and
deployment fingerprints, original document hashes, and proposed human review
statements. File counts are explicitly **artifact counts, not verified PDF page
counts**. Inspect every page before accepting. The single exact
`CLOSE PRESEND <displayed digest>` phrase plus Enter grants only closure, within
120 seconds. No argument, environment variable, stdin, imported file or saved
approval can replace this fresh TTY decision. Denial, interruption, timeout,
changed originals/source or state/lease conflict cannot close. Sources are
re-read after TTY review and must still equal the retained bytes.

The same original Slot and client locks stay held through review and the atomic
append. The old attempt becomes permanently CLOSED_PRESEND; only its reservation
is released, once. Its header, original history, source bytes and amounts remain
preserved. This command has no network constructor and never launches a successor.
Manifest V2 records original **documents** without pretending to count their
pages. Historical V1 manifest/recovery semantics remain supported unchanged.
`broker_history_verified` remains false: the Owner is explicitly adjudicating
original documents, not receiving software-authenticated Broker history.

## One separately authorized new attempt

Run in a new process only after a successful closure and separate Owner
authorization for the new attempt:

```sh
.venv/bin/python -I -B tools/ibkr_paper_buy_workflow.py --execute-successor \
  --approved-source-sha256 df803a4706e869933905edb95581e66b7642f4acc8bc1f8ea94abb1d4a22f059
```

The SDK defaults to the OS-account home's
`Applications/TWS API 1052.01/source/pythonclient`; `--sdk-source` is optional for
a separately reviewed nonstandard installation. It never installs or downloads
an SDK. The source pin is source selection, not order consent.

1. Enter fresh `LIMIT FEE_RESERVE MAXIMUM_RISK` USD values at the terminal. The
   account/client and exact instrument metadata come from the validated original
   header; new session/key identities are generated automatically.
2. The connection prompt displays the reviewed source and the exact new identity
   and terms. `CONNECT PAPER <account>` also claims this one new attempt; no
   redundant claim prompt is added. Existing Paper/balance premises still require
   their distinct confirmation. These steps authorize only acquisition and the
   durable attempt, not an order.
3. Claim plus new initial principal/fee reservation commit in one transaction in
   the **same canonical Slot**, before any transport is constructed. The original
   Slot/client leases remain owned for the full new run, including teardown.
4. The existing issuer acquires new cash, empty positions/orders, contract and
   quote evidence, performs the same risk/Kill Switch/source/expiry checks, and
   asks for the existing exact final per-order TTY approval. Only then can its
   existing durable send declaration and guarded SDK write run once.

No production fake transport, canonical-root override, approval-file, automatic
authorization, reconnect or retry option exists. Across worktrees or client IDs,
the original canonical journal remains the single gate. The old launcher keeps
its exists check and cannot create a second Slot. A previous offline-only claim
without a started attempt remains occupied; this increment does not automatically
convert or reset it.

## Stop and recovery behavior

Once successor_start commits, even a pre-send failure consumes that attempt.
UNKNOWN, partial writes, partial fills, conflicting callbacks or pending fees
retain **the successor's** full principal and fee reservation. No status enables
a repeat, SELL, cancellation or exit. The native journal is written under the
same canonical directory after the verified absence of old native evidence.
The core orders/fees decoder and reconciliation logic are reused, not replaced.

Recovery/inspection reports the current successor transmission, status and
reservation, with `reservation_released=false`, separately from
`original_reservation_released=true`. Nested header, claim and every core event
are reprojected and compared with the nested checkpoint. A crash before the
claim transaction leaves the old closed state; a crash after commit leaves one
occupied successor with its reservation. No reopening method resumes it.

Any stop prints a fixed safe message. Preserve the Slot, lock and native evidence
and investigate offline. Do not delete/rename/reset files, change clients or
worktrees, reuse consent, or loop the command. An occupied successor requires a
separately reviewed future resolution; this increment deliberately supplies no
third attempt. Failure before durable claim still grants no automatic retry:
any new invocation needs a separately authorized fresh TTY session and identity.

## Synthetic verification boundary

The subprocess verifier is a separate development harness. It creates only
explicitly marked fictional private roots, installs socket audit denial, and
uses FakeSocket. Tests create an old failure, resolve it in another process, and
start the successor in another process through the **actual launcher** argument,
source, canonical, SDK, real controlling-terminal and issuer chain. Only the
external test harness substitutes the fictional canonical root and socket;
production has no such flags. Another process without a controlling terminal
cannot approve via stdin. A real terminal Ctrl-C at final consent preserves the
new reservation and NOT_SENT state. Actual checks/results are in `PROGRESS.md`
and the separate incremental audit; they do not establish real Broker success.

## Optional functional acceptance profile

The default strict profile is unchanged. The separately scoped, default-off
[Paper Functional Acceptance V1](IBKR_PAPER_FUNCTIONAL_ACCEPTANCE_V1.md) can be
selected only for `--execute-successor` with `--paper-functional-acceptance`.
It uses the same canonical history, closure, fresh controlling-TTY approvals,
BUY/Stop/SDK/SQLite/native evidence pipeline and no-retry rule. It does not bypass
an occupied original Slot. Native AvailableFunds and TotalCashValue provide only
a limited current-capacity check; settlement and financing remain NOT_VERIFIED,
and strict_contract_pass is false. This option is not permission to connect or
order; independent authorization and unresolved original-history requirements
still apply. No real workflow action was performed for its development.
