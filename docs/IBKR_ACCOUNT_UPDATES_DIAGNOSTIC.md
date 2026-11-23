# Bounded Account Updates cash diagnostic

This is a default-disabled diagnostic selection in
`tools/ibkr_cash_readonly_once.py`. Without `--observe`, including when
`--account-updates` is present, the launcher only describes the source/profile.
The explicit `--account-updates` selection changes the one-shot diagnostic from
Account Summary to one exact Paper account's Account Updates initial download.
It does not run a fallback after a summary, reuse historical approval, or admit
funding. No execution/BUY/Slot/settings change is part of this mode.

A future separately authorized observation requires the reviewed source hash,
isolated Python 3.12.16, existing integrity-pinned SDK 1052.1 and protobuf 7.36.2,
and fresh scope-bound Owner controlling-terminal approval. The current account,
loopback endpoint, generated unused client ID, source/deployment digest and mode
are included in that scope. Evidence is isolated beneath the existing cash
profile's `AccountUpdatesV1` directory. No prior BUY evidence path is opened.

## Wire and evidence boundary

Only API hello/start, `reqAccountUpdates(True, exact_account)` and one
`reqAccountUpdates(False, same_account)` may be written. The last two writes have
separate once-only receipts. There is no retry, alternate account, summary,
positions, orders, market data or settings request. The existing ten-second
initial-download bound, thirty-second post-approval acquisition bound, lease, dual
clocks, source guard, bounded wire/callback buffers and unconditional physical
close are reused. Owner terminal input has a separate sixty-second deadline. The
selected mode does not extend these limits. Excess data
fails the capture instead of being silently truncated.

The initial download ends at `accountDownloadEnd(exact_account)`. All native and
classic `updateAccountValue`, `updatePortfolio`, `updateAccountTime` and download
end callbacks are retained in private raw evidence, including bounded tail data.
The offline analyzer reconstructs every native frame, verifies the exact pinned
SDK request payloads, replays the quiet official decoder and compares retained
callback source bytes. Account, request-window, completion, callback and source
conflicts remain diagnostic failures/findings. A malformed portfolio proto that
fails to produce its classic callback is not silently accepted.

Unsubscribe write completion means only a complete physical transport write; the
API supplies no unsubscribe acknowledgment here. `unsubscribe_acknowledged`
always remains false. Physical close, joined reader, no pending/buffered ingress
and the native close callback are separately checked. Unproven physical fencing
retains the client lease. An unsubscribe or partial-write failure cannot report
complete cleanup, even when disconnect fences the transport.

## Interpretation limits

`SettledCashByDate` is retained as text. No timezone, today's date, cutoff,
settlement amount, cumulative sum, or equivalence to scalar `SettledCash` is
inferred. Future settlement text never becomes a `CashObservation`, available
funds, funding admission or execution permission. Even an observed scalar
`SettledCash` remains diagnostic only.

The report explicitly identifies missing `AccountReady`, any non-true readiness,
repeated readiness, missing/repeated download completion, missing settlement key,
key/currency repetition, BASE variants, multiple currencies, segment variants
and `$LEDGER-` prefixes. Raw keys and all values remain intact; the analyzer does
not combine totals, segments or currencies. Text after download end is retained
and marked. The public output contains fixed conclusions rather than account
names or amounts. `DIAGNOSTIC_READY` means evidence is available for diagnosis,
not that fields are adequate or cash is usable. All reports deny authentication,
funding admission and execution authority; upstream cause stays indeterminate.

## Official basis and unresolved questions

- [Account Updates](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/updates)
  documents the request, four callbacks, readiness reset warning, currency/BASE
  and segment forms, and cumulative future `SettledCashByDate` values.
- [API changelog](https://www.interactivebrokers.com/docs/tws-api/changelog?filter=Update)
  lists the October 29, 2026 addition of `SettledCashByDate` documentation. This
  is not evidence of a minimum required server build or scalar replacement.
- [2026 TWS release notes](https://www.ibkrguides.com/releasenotes/prod-2026.htm)
  document the 10.47 `$LEDGER-` per-currency prefix option and 10.52 Python
  protobuf 7.36.2. This diagnostic neither reads nor changes that option.

The official date timezone and scalar/current-cash equivalence remain
unestablished. The coordinating investigator's separate retained-summary replay
found a complete exact summary request, three required USD values and summary
end, with `SettledCash` absent. That is not a root-cause determination. In
particular, informational raw packets preceded the summary write even though
their callbacks were dispatched after it; callback dispatch timing does not
establish an early-connect cause. The development verification below uses only
fictional synthetic evidence, never the real retained observation.

## Reproducible offline delta verification

`tools/verify_ibkr_account_updates.py --sdk-source <pinned-existing-sdk>` runs the
new diagnostic tests plus affected cash analyzer, runner and launcher regression
files. It stages the existing manifest-pinned SDK and installs a Python socket
audit denial. Invoke it with isolated Python under an OS sandbox denying network
and access to real AlphaForge private state. All sockets are test FakeSocket
objects, identities and amounts are fictional, and leases/evidence are temporary.
This verifier is not an observation/approval mechanism.


## Frozen local delivery and display-only commands

Candidate directory: `/private/tmp/alphaforge-account-updates-dev`. Base commit:
`41330d84414059107dd3b4c1260ade495a7dd09c`. The diagnostic delta was prepared locally and is being delivered on an independent
feature branch. GitHub delivery and exact-HEAD CI are recorded in the PR; this
candidate is not the deployed main.
Reviewed source inventory: `f1e82907679e2f5e57dcf88738ef23d08fc864045a73399585c4ba295b142b4c`.

Independent Astra High incremental review accepted the frozen change with no
unresolved finding: 147 affected tests passed in 14.82 seconds and 15 independent
adversarial tests passed in 1.41 seconds. Developer final matrix separately passed
147 tests in 14.40 seconds. The P3 forbidden-helper fail-closed finding was fixed
and independently verified. See [audit](IBKR_ACCOUNT_UPDATES_DIAGNOSTIC_AUDIT.md).
The original four evidence artifacts remain unchanged; the coordinator's
[read-only findings](IBKR_CASH_OMISSION_REPLAY_20261122.md) are separate evidence,
not attributed to the developer/reviewer.

Fresh offline processes for both original Summary and Account Updates description
returned OFFLINE_NO_NETWORK, broker_connected=false, execution_authorized=false,
funding_admitted=false and this exact source digest. The candidate's own venv
uses locked Python 3.12.16 and protobuf 7.36.2; the existing SDK is unchanged.

Offline inspection:

```sh
cd /private/tmp/alphaforge-account-updates-dev
.venv/bin/python -I -B tools/ibkr_cash_readonly_once.py --describe --account-updates
```

The following is DISPLAY ONLY, NOT EXECUTED. The previous real-run authorization
is spent. A separately authorized new observation and fresh in-person TTY consent
are required before this command may run. The existing entry asks for the current
Paper account; no handwritten config, Proposal or hash calculation is needed.

```sh
cd /private/tmp/alphaforge-account-updates-dev
.venv/bin/python -I -B tools/ibkr_cash_readonly_once.py --observe --account-updates \
  --approved-source-sha256 f1e82907679e2f5e57dcf88738ef23d08fc864045a73399585c4ba295b142b4c \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

Only diagnostic preparation is ready. Real Account Updates behavior, emitted
fields and omission cause remain unverified; funding/execution authority remains
false. No new Broker request, BUY/closure, historical Slot access or TWS change
was made during this delivery. No further development stage is started.
