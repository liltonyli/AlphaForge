# IBKR Paper V1.0 acceptance record

## Disposition on 2026-11-28

The assessment used main `38398ec3abe1dc70a99dffa2edb8444e1dc27003`.
The source contains the supervised single-order design. **Operational enrollment,
Paper execution and final real V1.0 acceptance remain NO-GO.** No real order or
enrollment was performed during this review. See the current
[release integration](#release-integration).

| Capability | Implemented, reviewed and merged | Evidence from a real Paper environment | Remaining acceptance condition |
| --- | --- | --- | --- |
| Account identity and activity | The scoped observer and operational session validate the singleton managed account. PRs #92–96 include independently reviewed code paths. | A supervised T0 query completed. The Owner confirmed that TWS manual trading, Mobile and other clients left no additional pending orders. This statement is `OWNER_ATTESTED`. | Independent account-wide open-order evidence at an identified cutoff remains `UNVERIFIED`. The operator must also verify the intended login and exclusive custody for a new session. |
| Historical fills and obligations | The operational history verifier locks both journals for reading, replays the originals in memory with the pinned SDK, matches both Flex confirmations and carries the historical claims forward. Merged in #92, following #86–91. | Current originals passed replay. The SELL retains broker correlation `MATCHED` and local `CONFLICT`. Retained cash, fees and the historical lot carry forward. | Independent historical byte custody and trusted historical time remain unverified. No reserve has been released. |
| Funds, positions and risk | #92 reacquires the singleton account, positions, orders, contract and quote. BUY requires USD AvailableFunds and TotalCashValue. SELL requires AvailableFunds for fees and an eligible share from an archived new BUY. Both keep the non-revolving budget and historical claims. | Historical admission inputs can be replayed. A statement or earlier observation has its own cutoff. | Fresh, consistent evidence in the actual authorized order session, within regular XNYS hours. Strict settlement, financing and final fee sufficiency remain unverified. |
| Stop, lease, idempotency and recovery | #91–92 implement foreground Stop, cooperative local client lease, single-use approval, durable registration of the attempted order, watermarks, and freeze on uncertain transmission. | Prior Paper attempts produced historical journals and a retained conflict. | Repeatable real operational recovery has no sign-off. Operational recovery preserves the freeze. The simulation's pre-send retirement path cannot authorize an operational retry, cancellation or release. |
| Per-order approval, execution and reconciliation | The reviewed #92 entry uses separate connection and order confirmations. It checks the exact payload at the physical write and requires native order, execution and associated commission evidence to archive. | The predecessor BUY and SELL issuers have corroborated fills. The reusable operational profile has completed supervised synthetic lifecycles. | One authorized, eligible operational session must produce its own exact approval, execution evidence, consistent archive and independent broker reconciliation. An ambiguous result freezes the session. |

## Independent evidence and its scope

The two original Flex confirmations match the journaled events. Separate local
exports corroborate both confirmations. Daily audit records corroborate the two
execution identifiers and order references. Selected account activity
statements for two intervals through November 27 corroborate both expected
trade rows, quantities, prices, timestamps and commissions. A third interval
through November 26 corroborates the BUY alone. These materials leave the
next day's working-order population unresolved. The private acceptance packet
records the T0 count and local completion time. T0 returns
`ACCOUNT_WIDE_ORDER_COVERAGE=UNVERIFIED` and supplies no broker wall-clock
timestamp. The Owner's attestation retains separate provenance.

IBKR describes Trade Confirmation reports as execution reports. The TWS Audit
Trail covers a selected day's orders and trades. Broker evidence for a working-order
count must identify the intended Paper account, observation time, open-order
scope and active filters. A broker-generated unfiltered account view with a
count or complete rows can support a point-in-time finding when its scope is
verified. Preserve the original privately and document any earlier/later gap.
[Trade confirmations](https://www.ibkrguides.com/brokerportal/performanceandstatements/tradeconfirm.htm) · [TWS audit trail](https://www.interactivebrokers.com/support/faq/content/query-all-orders-trades-account-29081192) · [Working-order filter](https://www.interactivebrokers.com/support/faq/content/only-see-open-orders-mosaic-27271536)

## Evidence custody

The two journals and two original confirmations match all four digests in the
previously saved local baseline. The preserved BUY journal matches its original.
The earlier record identifies its clock as local and its independent custody as
pending (`LOCAL_TIME_UNTRUSTED`, `INDEPENDENT_CUSTODY_PENDING`). A matching file, local creation time, deterministic SDK replay and
corroborating broker events answer different questions. None establishes the
original journals' exact bytes on the historical trade dates.

The earlier assessment identified two custody paths.

1. Compare all four current digests with an independently retained prior
   receipt or preserved original copies of known provenance. Document which
   files and time interval that source can establish.
2. Where prior custody cannot be reconstructed, preserve the historical gap.
   Establish a prospective baseline from a fresh locked replay. Keep the four
   digests and originals in private custody, obtain independent retention or a
   dated receipt, and verify the opening on a separate copy. Document the first
   defensible point in time. Any decision to accept this narrower assurance in
   place of lost historical assurance requires explicit Owner disposition and
   independent risk review before enrollment. The current enrollment contract
   still requires independently retained pins.

The historical cash and share claims remain in place under either path.
See the [operational runbook](IBKR_PAPER_OPERATIONAL_V11.md) for the enrollment,
Stop, authorization and recovery contracts.

The Owner accepted the prospective custody path from the November 28
commitment, with independent retention and Astra High review of the four-file
baseline. Historical trade-date byte custody remains `UNVERIFIED`. Enrollment
still needs the privately retained pins and the locked history recheck.

### Prospective private-repository commitment

The Owner authorized publishing this blinded commitment in the private repository.

```
784bac0af6ac4a80aff4a555fc4b01a2abab0cb50976dfe124eb720045dfc99c
```

The opening uses a fresh random 32-byte salt. Hash the ASCII domain
`AlphaForge/PaperV1/history/v1` and a NUL byte, followed by the raw salt. Then
append each ASCII role, a NUL byte, and its raw 32-byte file digest. The role
sequence is `buy_journal`, `buy_confirmation`, `sell_journal`, `sell_confirmation`.
The commitment is the lowercase hex encoding of SHA-256 over those bytes.
The private opening is retained locally. Verification with the correct opening
succeeded and a changed commitment was rejected.

The GitHub merge event and the CI run on the resulting commit provide a
service-observed reference for this commitment from publication onward. Use
the immutable commit that contains the value when verifying it. Git author
dates and the local observation time cannot establish earlier custody. The
opening, originals and four individual digests require separate private
retention. No enrollment or release decision consumes this commitment.

## Verification

The evidence inspection opened the originals read-only, used the existing
shared locks and performed SQLite replay in memory. A macOS network denial and
a Python socket audit hook isolated the native replay. Private files, account
identifiers, individual digests and raw trade data are retained outside Git.

Development ran 545 existing identity, readiness, execution admission and
physical-send gate cases. An independent Astra High reviewer ran 321 operational,
reusable execution, supervised lifecycle, remediation and crash-recovery cases
with the pinned SDK, network denial and synthetic custody. All passed. The
independent run reported six Python fork/forkpty deprecation warnings. The
test runs establish offline behavior. The real operational release disposition
remains blocked on the conditions above.

## Release checklist

Use this checklist for the first order through the reusable operational profile.
Record the decision, scope, evidence cutoff and reviewer for each gate. Keep
account identifiers, original broker reports, individual evidence pins, approval
values, exact order identifiers and register artifacts in private custody. Keep
the shared acceptance record sanitized.

| Evidence grade | How to record it |
| --- | --- |
| `VERIFIED` | State the verified claim, source and cutoff or interval. The historical fills corroborated by the matching broker confirmations are verified within their scope. |
| `OWNER_ATTESTED` | Record the Owner's first-hand statement, scope and time with its own provenance. |
| `UNVERIFIED` | Record the exact missing scope or evidence, including any unresolved time gap. |
| `CONFLICT` | Identify the specific discrepancy, retain both sources and preserve the freeze and reservations. The historical SELL's broker `MATCHED` finding and local `CONFLICT` both remain in the record. |

### Offline release review

- [x] The assessed main revision has an operational entry, a bounded one-shot
  observer and the synthetic regression and independent review results above.
  The two historical fills are corroborated at their stated cutoffs.
- [ ] Verify the exact proposed release revision against the repository's CI
  and protected source inventory. Run the pinned SDK regressions with synthetic
  evidence and both documented network denials when the macOS prerequisites are
  available. Record the exact revision, commands, results and any skipped or
  unavailable check. See the [operational verification command](IBKR_PAPER_OPERATIONAL_V11.md#offline-verification).
- [ ] Verify the proposed deployment's source fingerprint, Python installation,
  SDK manifest and dependency lock. The no-argument operational and observer
  entries are inert fingerprint checks. Compare their output with an
  independently reviewed value. The source approval for `224202f` is specific
  to that revision's fingerprint. A changed source inventory needs a fresh
  review. The operational launcher binds the enrolled checkout and executable.
  A mismatch or unavailable prerequisite blocks that entry.

### Release integration

The current release denies `--enroll-history` and `--execute-paper-once` with
exit status 2 and `Stopped. Operational release requires independent evidence.`
This happens before opening custody, loading the SDK or requesting terminal
consent. The operational core and socket boundary also enforce the closed release gate.
The strict release path requires an independently verified cutoff and custody.
The [prospective BUY proposal](ADR_IBKR_PAPER_PROSPECTIVE_ACCEPTANCE.md)
sets out a separate, limited functional decision when global coverage remains
unverified. Both modes stay closed pending a reviewed implementation. There is no user or
CLI enable override for this release. The guard changes the source fingerprint.
The no-argument launchers remain available for offline fingerprint checks.
The separately consented T0 observer is limited to its scoped read-only query.
The historical BUY and SELL transports are retired. The historical SELL
correlation tool serves its original detached review.

### Before enrollment or a new session

- [x] Recognize the previously completed supervised Paper T0 with
  `OBSERVED_ACTIVE_ORDERS=0` at its local observation cutoff. The independent
  coverage result was `ACCOUNT_WIDE_ORDER_COVERAGE=UNVERIFIED`. The separate
  `OWNER_ATTESTED` statement concerned other clients and manual activity at the
  time. The scoped observer counts qualifying paired order and status callbacks
  through its completed query. The recorded cutoff uses the local clock.
- [x] Record the accepted prospective custody disposition. See
  [evidence custody](#evidence-custody).
- [ ] Establish a new prospective cutoff for the intended Paper account. Record
  scope, account, times and clock sources, complete rows/counts, filters, known
  channels and the supervised interval. A fully evidenced zero supports the
  strict point-in-time finding. For a limited-evidence trial apply the separate
  [proposal and stop conditions](ADR_IBKR_PAPER_PROSPECTIVE_ACCEPTANCE.md).
  Historical gaps keep their prior grades. A new API-visible zero alone is insufficient.
- [x] End outreach for account-wide proof per the Owner's decision. Preserve
  existing replies, receipts and their scope. A support response is not a
  prerequisite for the prospective review. This decision establishes no new
  broker fact and makes no finding on any other inquiry.
- [ ] Obtain separate one-time Owner authorization for offline enrollment at the
  fixed operational paths. Require effective release eligibility and independent
  source and evidence pins before using `--enroll-history`. The locked replay
  must recheck the exact retained BUY principal and BUY fee reserve, the original
  SELL fee reserve, the successor SELL fee reserve and its one-share reservation
  against the historical lot. The foreground Owner reviews the exact account and
  claims privately and completes the single-use `ENROLL PAPER HISTORY`
  confirmation. Verify the register and both custody watermarks under the
  [operational runbook](IBKR_PAPER_OPERATIONAL_V11.md#offline-preparation-and-enrollment).
  Enrollment leaves Paper transport disabled.

### One authorized Paper order

The general guarded design below covers two sides. The proposed prospective
trial is limited to the first one-share BUY. Its first claim must exhaust the
entire trial, including after successful archive or interruption.

- [ ] Verify the intended personal Paper TWS login, exact enrolled account and
  client ID, loopback `127.0.0.1:7497`, API write setting, synchronized clock,
  exclusive custody and regular XNYS hours. Obtain fresh independent working-order
  evidence at a known cutoff, account for any gap through the order review and
  stop if a required source or intervening activity is unaccounted for. Historical observations
  and Owner attestations retain their own cutoffs and provenance.
- [ ] Obtain one-time Owner authority for this specific proposed session and
  separate foreground `CONNECT REAL IBKR PAPER` consent for its single connection.
  Any new T0 observation is a separate action with its own `OBSERVE ONCE` consent.
  `--observe-once`, `--enroll-history` and `--execute-paper-once` identify guarded
  actions. A source pin, prior consent, offline result or merge grants no authority
  for any of them. See [release integration](#release-integration) for entry status.
- [ ] In the authorized order session require fresh, consistent native account,
  positions, orders, contract, quote and funds. Confirm no open orders. For a BUY,
  require the applicable flat position and fresh USD AvailableFunds and
  TotalCashValue. For a SELL, require the eligible share from an archived new BUY,
  independent current position evidence and AvailableFunds for the fee. Preserve
  historical holds and verify the remaining non-revolving USD 2,000 budget. Review
  the one-share SPY LMT/DAY terms, side, limit, fee allowance and expiry. The
  Owner's separate, unexpired `APPROVE PAPER BUY` or `APPROVE PAPER SELL`
  confirmation binds the exact encoded order and permits a single physical
  submission. The proposed trial ends at the first claim. Any later order is
  outside its authority.
- [ ] Close the session and inspect its result. The candidate success is
  `ARCHIVED` with `FILLED_OBSERVED`, one complete approved frame, consistent
  terminal status and executions, associated fees and `retry_authorized=false`.
  Treat interruption, partial or uncertain write, missing or conflicting callbacks,
  fee discrepancy, unresolved custody or failed cleanup as a stop. Preserve the
  register, attempt, enrollment, watermarks, evidence and reservations. Keep
  `POTENTIALLY_SENT` / `UNKNOWN` frozen even when the local receipt shows zero
  bytes. Stop cannot recall handed-off bytes. Keep the next action blocked. The
  operational path provides no automatic retry, cancellation, reset or pre-send
  retirement.

### Independent broker reconciliation and exit

- [ ] After the one order, obtain separate one-time Owner authorization for
  read-only broker evidence collection. Preserve the original trade-level Flex
  confirmation, available broker order/audit history, and working-order and
  position evidence at a stated post-order cutoff. Use the scope required for
  the selected decision and retain any global coverage limitation. Record the exact Paper
  account, date/timezone, filters, complete pages or rows, all-client/manual
  coverage, corrections and any timing gap. Trade confirmations establish
  executions for their covered terms and interval. Working orders and positions
  need their own scoped evidence.
- [ ] Have an independent reviewer join the approved terms, physical write,
  native archive and broker originals by the exact Paper account, full order
  reference, SPY contract, side, quantity and order time. Reconcile Filled status,
  the one-share execution total, execution IDs, USD fills within the approved
  limit, and commissions by execution and in total against the native archive and
  approved fee allowance. Compare API order ID, permanent ID and statement or
  brokerage order IDs only where the sources expose the same namespace. If
  missing identifiers prevent a direct match, use other linked original broker
  evidence to establish an unambiguous join. Verify timestamps in their stated
  zones, the expected position and absence of unexplained orders, fills, fees or
  corrections. Keep source provenance with each conclusion. Missing or ambiguous
  correspondence leaves reconciliation open and holds in place.
- [ ] Record the terminal result, independent matching finding, evidence cutoffs,
  remaining financial limitations, and explicit Owner and independent review
  disposition for the exact claim. A limited functional pass retains account-wide
  coverage as `UNVERIFIED` and keeps strict release at NO-GO. Until every applicable gate is
  evidenced, keep enrollment, execution and final acceptance **NO-GO** as applicable.
  A successful local archive alone is insufficient for acceptance. Settlement,
  financing and strict financial validation remain unverified under Paper
  Functional Acceptance. This checklist grants no authority to release any
  historical or uncertain reservation or to perform another order.
