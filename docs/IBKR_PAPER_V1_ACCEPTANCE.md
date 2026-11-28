# IBKR Paper V1.0 acceptance record

## Disposition on 2026-11-28

The assessment used main `38398ec3abe1dc70a99dffa2edb8444e1dc27003`.
The supervised single-order implementation is available. **Operational enrollment,
Paper execution and final real V1.0 acceptance remain NO-GO.** No real order or
enrollment was performed during this review.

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

Two acceptance paths remain available.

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
