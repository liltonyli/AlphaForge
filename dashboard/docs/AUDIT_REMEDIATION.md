# Dashboard V0.2 targeted remediation — 2026-11-23

This is an implementation disposition and targeted re-review handoff, not independent
acceptance. The original audit verdict remains NO-GO until the reviewer reassesses the
changes and outstanding browser acceptance. Real-data integration is NOT VERIFIED.

## Revision and scope

- Audited implementation/parent: `eee6baca8e4be0e354c42c4ad132c31a7aaae596`.
- Original base: `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`.
- Same branch: `feature/dashboard-v0.2-readonly-integration`.
- Same worktree: `/Users/tonyli/Desktop/AlphaForge/AlphaForge-dashboard-v0.2`.
- Exact HEAD, branch, root, clean status and base ancestry were checked before edits.
- No changes to protected source, dependencies, financial engines, execution, approvals,
  SQLite, other worktrees or stashes. No Broker connection, private evidence access,
  real-source export, orders, push, PR or merge.

## Findings and implementation disposition

| Finding | Original severity / disposition | Implemented remediation | Acceptance |
| --- | --- | --- | --- |
| AF-AUD-01 | MEDIUM / blocking | Strict publication structures and cross-file relationships | Targeted independent re-review pending |
| AF-AUD-02 | LOW / nonblocking | Descriptor identity and configured-path recheck after consumption | Targeted independent re-review pending |
| AF-AUD-03 | LOW / nonblocking | Absolute accepted-connection deadline, one joined watchdog | Targeted independent re-review pending |

### AF-AUD-01: research publication integrity

Before changing production code, the four audit reproductions were added as rejection
tests against an exact tracked-file copy of the original implementation. All four failed
with `DID NOT RAISE Rejected`: truncated signals; altered research return; relabelled
synthetic provenance; removal of declared benchmark files. Every mutation recomputed
the unauthenticated COMPLETE inventory/hashes. These are intentional red-test results,
not four failures remaining after remediation.

`backend/publication.py` follows the existing producer contracts in:

- `src/alphaforge/strategies/{research,provenance,base,evaluation}.py`;
- `src/alphaforge/backtesting/{reporting,models,contracts,actions}.py`.

The service does not import or execute these producer modules. Test fixtures invoke only
their synthetic producer paths. The validator checks exact required JSON fields, types,
supported provenance schema, configuration digest, source/software/strategy declarations,
dataset hash inventories, signal/order/fill identities and sessions, snapshot/CSV
correspondence, and duplicated published metrics. It checks already-published difference
identities using the producer's Decimal context; it does not calculate new performance
metrics from prices, replay accounting, or change values in the output.

The currently implemented producer supports only `synthetic_demonstration_only`,
`provider=synthetic`, `illustrative=true`, and raw synthetic prices. That structural
contract is checked across research, configuration and report bundles; changing prose
labels cannot authorize a historical-data adapter. Unknown/unsupported schemas fail
closed. Four existing built-in strategies remain supported; custom/legacy reports
remain outside the Dashboard contract.

Benchmark inventory is derived from declarations and published input symbols, not solely
from the writer-controlled COMPLETE list. A declared benchmark with input data requires
its full bundle even when there were no fills. An absent-input benchmark must have the
producer's unavailable state and no bundle. Explicitly omitted optional benchmarks are
permitted; undeclared artifact bundles are rejected. Corporate-action report extensions
are required exactly when declared, including the producer's benchmark subset semantics.

All JSON artifacts and the equity CSV are structurally checked. PNG charts remain opaque,
bounded, hash-checked files: they are neither interpreted nor served. Methodology and
scientific validity are not independently established. Unique metrics such as annualized
return are type-checked, not recomputed from the equity curve. Consistently forged files
remain possible for a local writer; neither a matching hash nor internal agreement is
authenticated Broker/market-data provenance.

### AF-AUD-02: display-directory substitution

The reader captures the original directory descriptor fingerprint, checks it after the
two snapshot reads, then safely walks the configured absolute path again and compares
the directory fingerprint. Owner/mode, no-follow and size restrictions remain unchanged.
Tests replace the directory with a new directory, a symlink, or no directory between
reads; all cases clear account/quote data. This is bounded consistency checking, not
protection against a hostile process with the same user rights.

### AF-AUD-03: slow clients

The server retains one synchronous request handler and a finite listen backlog. A single
two-second watchdog starts when the accepted handler is set up. It shuts down both
socket directions even if the peer keeps making progress, so the inactivity timeout
cannot be extended by trickling headers. Handler finalization cancels and joins the
watchdog before the next request. There is no worker pool, growing thread population,
application task queue, new framework, or new outbound connection primitive.

Loopback tests cover trickled request lines and headers, subsequent health responsiveness,
connection shutdown, timer reclamation, and recovery from an oversized request line.
The tests shorten the same deadline to 0.3 seconds and assert the next health request
completes within 1.5 seconds. They do not turn the service into a hardened multiuser host.
Sustained local connection floods can still deny availability; a socket deadline cannot
preempt an OS-stalled disk read or arbitrary Python computation. Existing file/count/byte
bounds remain in force. No OS-enforced filesystem/network isolation is claimed.

## Verification and remaining gates

See the dated remediation section in `../VERIFICATION.md` for commands and actual counts.
The original independent audit and implementation history are retained unchanged.
The 64 SDK-dependent core skips are not passes. Browser automation was checked again
and returned `The browser access host is unavailable`; browser interactions, mobile
layout, refresh cancellation and disconnect behavior remain NOT VERIFIED.

Independent targeted re-review should:

1. Re-run all four original mutations with recomputed COMPLETE manifests, then inspect
   source/classification, metric, optional-benchmark and corporate-artifact checks.
2. Re-run directory replacement and slow-client tests, including Host/Origin/method guards.
3. Compare protected inventory/digests with the audited parent and original base.
4. Complete browser acceptance separately; do not infer it from SSR or static checks.
5. Issue a new acceptance verdict. This implementation record does not close the audit
   on behalf of its reviewer and does not authorize real-data integration.


## 2026-11-23 — AF-AUD-01 final targeted remediation

The candidate addresses the five independently reproduced failures at
`34ab52839e8681b9df9f7a3aeaf83acc4831f2f5`. Automatic approval review initially rejected two worktree writes, citing the previous
read-only audit. The user then explicitly authorized these two implementation/test
files, necessary audit documents, progress notes and one local commit in this development
thread. Independent audit threads retain their read-only restriction. No independent
acceptance is claimed.

### Producer contracts and corrections

- Benchmark comparison uses the exact complete snapshot-session sequence, following
  `backtesting.metrics.compare_benchmark`. Middle-session changes fail closed.
- Open-position episodes follow the integer quantity timeline in
  `strategies.evaluation.evaluate`: corporate actions precede trades on each session,
  nonzero held splits replace the quantity, buy/sell fills add/subtract shares, and
  dividends leave share quantities unchanged. Final positive quantities must match
  the last portfolio snapshot and the published episode count. No performance,
  cash, cost-basis or P&L calculation was added.
- Each complete order requires exactly one creation event and one matching terminal
  event, keyed by session, kind and order ID. The existing trade/order/fill checks bind
  those terminal events to fills. Rejected and expired orders retain their distinct
  event types. Unrelated events are outside the fill count.
- Both report-level parameter and nested specification copies receive the existing
  strategy schemas before equality checks, rejecting float/int and bool/int aliases.
- Internal RSI/z-score Decimal parameters use finite, bounded parsing and preserve
  their original strings. Existing 2 MiB file bounds cap parsing, including coefficient
  and exponent text. Decimal's representable exponent bounds and the existing
  magnitude restriction remain enforced. Zero exponents and long precision remain
  intact. Display/API Decimal validation is unchanged.

### Evidence and verification

All five permanent regressions were first run against the unmodified implementation:
5 failed, 0 passed, 0 skipped, 63 deselected. Separate API reads of those exact artifacts
confirmed four AVAILABLE results and one ERROR for the legitimate Decimal publication.
Every contradiction recomputed its COMPLETE inventory and hashes.

An intermediate expansion had eight fixture failures: QQQ prices had been changed for
a SPY-only split, and an RSI fixture had no strategy fills. After correcting these
fixtures, four benchmark-event fixture failures remained because rising opening prices
made the benchmark order unaffordable. The tests now use fixtures that actually contain
the respective fills. These were fixture failures, not successful product checks.

The final candidate adds targeted coverage for nested types, event identity/cardinality,
optional/absent/unfilled benchmarks, dividends, splits, signed/exponent zeros, long
Decimal coefficients, malformed/nonfinite/oversized representations and the four
original rejection cases. Publication consistency still provides no authenticated
market/Broker provenance. AF-AUD-02 and AF-AUD-03 production files are untouched.
Browser acceptance and real IBKR integration remain unverified.

Verification counts and protected digest results are recorded in the associated progress
entry. Independent re-review should rerun all five new cases, the original four
rejections, legitimate producer variants, and compare the protected inventory against the final
local remediation commit. Implementation testing cannot close
AF-AUD-01 independently.

## 2026-11-23 — Narrow follow-up on the two producer-contract findings

The starting commit was `eec7f29f89d0164083289c46aaca171afb3ee4c1`. A complete
producer-generated publication with `RegimeConfig.trend_band=Decimal("0E-1000")`
returned ERROR, while the ordinary `0.01` control was AVAILABLE. All three
regime thresholds now use the existing bounded internal parameter parser, which
preserves their serialized strings and configuration hashes.

The earlier quantity timeline trusted the published split's output and used
its input only as a truth test. A producer-generated 36-to-72 share split with
its input changed to 37 passed after regenerating COMPLETE. Strategy and
benchmark bundles now match split records to the declared event ID, symbol,
and XNYS session date, then apply the existing split-before-fill ordering.
The published input must equal accumulated shares. Both ratio components must
be positive and at most one billion, the ratio must be nontrivial, and exact
integer division must produce the published output within the producer's share
bound. Each split declaration must match one record. These checks use share
quantities and published split terms only.

The regression cases cover the original mutation, zero-held benchmark splits,
post-split quantity contradictions, fractional and unsupported ratios, the
one-billion-share limit, and two consecutive held splits followed by a sale
that closes the episode. The ordinary, absent, and unavailable benchmark
cases remain part of the targeted selection. Implementation verification is
recorded in `docs/PROGRESS.md`. A read-only re-review should compare this
increment to the starting commit, rerun the two findings and the five earlier
cases, and confirm the protected source inventory against the original feature
base. Browser acceptance and real IBKR data integration remain unverified.

## 2026-11-23 — Contract closure for regime ranges and action schedules

The starting commit was `c1a7716713c20086ead4859dad0397cf9bedd996`.
All six out-of-range regime values and the duplicate same-session zero-position
split returned AVAILABLE on that revision after the tests regenerated the
configuration and publication hashes.

Regime thresholds now use the parsed Decimal for exact comparisons.
`high_volatility` is in `(0, 1e18]`, `trend_band` is in `[0, 1)`, and
`drawdown_trigger` is in `(0, 1]`. The underlying finite-number and size checks
still apply. The original serialized strings are preserved, including exponent
zeros and signed zeros generated by the producer.

Every corporate-action schedule now checks event IDs and action keys for
uniqueness. The action key includes the kind, symbol, and session. For a
dividend declaration the session is based on its ex-date. The strategy and each
benchmark validate their own schedule, so a split may appear in both reports.
Valid same-session splits and dividends, distinct-session zero-position splits,
and distinct-session held splits all passed. The existing share arithmetic,
ratio, divisibility, and split-before-fill checks also passed.

The previous review's two temporary files passed all 16 cases against the
candidate. Permanent regressions cover all six invalid regime values, repeated
same-session splits and dividends, and an event ID collision across kinds.
Verification counts are recorded in `docs/PROGRESS.md`. Independent acceptance,
browser acceptance, and real IBKR data verification remain pending.
