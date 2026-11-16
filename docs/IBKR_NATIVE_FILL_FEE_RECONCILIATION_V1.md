# Offline native fill and fee reconciliation V1

Status: local implementation; independent Astra High audit pending.
Funding Admission: **NO-GO**. Paper Execution: **NO-GO**. Live Trading: **NO-GO**.
This is Phase 1 offline research infrastructure. No real Broker operation,
funding admission, financial booking, reservation release or spending is enabled.

## Preconditions and scope

Base: `e9d5ab60416d2422ce4711971e30db57dd5831c8`. Before implementation, the
GitHub main branch API returned exactly this commit; PR #65 was merged to it;
post-merge push [CI #119](https://github.com/liltonyli/AlphaForge/actions/runs/43825187765)
was completed/success. The original main worktree was clean. Development uses
`feature/ibkr-native-fill-fee-reconciliation-v1` in
`/private/tmp/alphaforge-ibkr-native-fill-fee-reconciliation-v1`.

The new `ibkr.native_reconciliation` module accepts the original
`NativeJournalBinding`, `observations.Policy`, explicit UTC evaluation time and
registered limits/optional verified SDK wrapper. It reopens the existing journal
and obtains its recomputed `RecoveryReport`. It does not accept a cached report,
caller-created reduced snapshot or a fabricated consistency flag as evidence.
The only optional additional input is `SellClaims`: a hypothetical quantity,
existing `PositionOwnership` and `LocalReservations` claims, and a tri-state
external-activity declaration. These are diagnostics, never inventory proof.

```python
from alphaforge.ibkr.native_reconciliation import reconcile_native_journal

report = reconcile_native_journal(
    original_binding,
    original_policy,
    evaluated_at=evaluation_time_utc,
    # wrapper_type=verified_sdk.wrapper,  # Required for a registered Protobuf journal.
)
public_diagnostics = report.to_json()
```

The caller must close any current journal writer before this operation, which
uses the existing exclusive local lease. An unavailable/busy/corrupt journal
produces INVALID with fixed diagnostics. It never creates a replacement file,
repairs evidence, retries an order or invents zero totals. SQLite opening may
acquire/create the existing lock sidecar or perform normal SQLite recovery;
this is not a new read-only SQLite connection mode. The projection makes no
application append, checkpoint update or financial mutation.

## Reused architecture and unchanged contracts

Inspected the actual Bridge, observations Reducer, native journal, execution
admission/evidence, financial coverage, Paper readiness, Module 4 lifecycle,
Paper reconciliation, canonical SQLite, decimal arithmetic and Risk contracts.
Related native evidence, persistence/recovery and Module 4 design documents were
read before implementation.

| Existing infrastructure | Reuse |
| --- | --- |
| `callback_bridge` / `observations` | Original Classic presence/correspondence and paired Protobuf validation, exact identity, native values, deduplication, correction quarantine, packet/request/generation bounds |
| `native_persistence` | Unchanged explicit registration, source hash/provenance checks, full prefix replay, checkpoint comparison, freshness, immutable reservation/transmission claims |
| `paper.storage` | Unchanged StateStore schema v2, exclusive lease, transaction/hash chain/revision checks; no new tables or profile |
| `paper.fake_models` | Original PreparedOrder, idempotency key, Reservation and Transmission types; never convert native facts to FakeObservation |
| `financial_admission` | Existing AdmissionOutcome and closed validation vocabulary |
| `execution_evidence` | Existing ownership and local-reservation types for optional SELL diagnostics |
| `observations.number` / `backtesting.decimal_math` | Existing bounded numeric semantics and isolated 80-digit Decimal arithmetic |
| `paper.reconciliation` / M2 / M3 | Preserve observation-only, missing-is-unknown, source-unverified and no-positive-permission boundaries |
| Risk / M4 / Kill Switch | Unmodified; no invocation that books native fills, alters reservations, rearms or dispatches |

No existing production file, financial contract, accepted execution contract,
codec or persistence schema is changed. There is no second callback decoder,
order state machine, ledger, transport or issuer. Contract A/B, Funding Decision
ADR, M1-M4 and the Supervised Exposure **PROPOSED / NOT ACCEPTED** status remain.

## Identity, deduplication and provenance

The existing journal binds the exact original PreparedOrder (including intent,
quantity, limit, fee budget and preparation time), local IDs/idempotency key,
account/session/client/owner/lease/database/policy and canonical native
account/clientId/orderId/permId/conId/symbol. A changed registration cannot reopen
the same file. Every callback generation/request/packet and its source ordering
is revalidated by the existing journal replay. STK/USD and the initial universe
remain the only supported profile. Expected BUY/SELL is compared to BOT/SLD.

Exact execId identifies a native execution within that pinned order. Identical
observations under query reqId and asynchronous -1 fold once; request identity
remains provenance. This does not broaden the existing single-request policy:
arbitrary request IDs or another generation still quarantine. Repeated original
receipts remain the journal's no-op import; repeated callbacks remain captured.
Conflicting same-execId values, representations or identity fail closed.
`orderRef` remains opaque retained source, not an inferred local idempotency key.
The externally registered PreparedOrder/native association is a claim, not proof
that the order was sent or that a Broker authenticated it.

The returned private `native` view retains original callback bytes, float hex,
Decimal representations, generation, sequence, packet/message IDs and native
execution times. Journal receipts retain source references, hashes, SDK version,
acquisition/expiry and declared coverage intervals. No source is overwritten;
all committed prefixes remain in the original journal. This is not retention of
whole external network frames or proof that the source producer was a Broker.
Public JSON exports only fixed enum findings and false authority flags; no raw
IDs, paths, hashes, amounts, timestamps, source bytes or observation counts.

## Quantity and fee semantics

- Sum each distinct validated execution's Decimal `shares` exactly once. There
  is no float quantity arithmetic or inferred execution from status.
- `observed_quantity` is the sum of supported observations, never an account
  balance. No executions yields None, not zero.
- `unobserved_order_quantity = original quantity - observed quantity` is only
  arithmetic against the original order. It is not open/working/cancelled
  Broker remainder. `actual_remaining_quantity` is always None, even when the
  whole original quantity is observed.
- Cumulative intervals `[cumQty - shares, cumQty]` must not overlap. Gaps are
  INDETERMINATE; overlap or totals beyond the original order are BLOCKED. Sorting
  these intervals is an arithmetic compatibility check, not inferred exchange
  chronology; original evidence ordering is unchanged. Out-of-order compatible
  partial fills are supported. No gap is imputed.
- Identity, quantity/cumulative or commission conflicts suppress usable quantity,
  remainder and fee totals while preserving original private evidence. Reports
  may retain association counts as diagnostics, never valid financial totals.
- Native orderStatus intentionally projects identity only under the accepted
  Bridge contract. Its source quantities/status remain retained but unconsumed.
  Status comparison explicitly stays INDETERMINATE; a terminal label cannot
  synthesize missing fills or establish historical completeness. Supporting
  numeric status comparison would require a separately reviewed native contract
  extension, not a second decoder here.
- Native prices and avgPrice remain original evidence. No exact executable-price,
  weighted average, notional, funding or settlement calculation is introduced.
  Pending price revisions and unsupported native fields use existing quarantine.
- Fees associate only by exact execId. Missing is None; explicit supported zero
  is an observation. Orphans stay unresolved. Duplicate identical commissions
  count once. Conflicting amounts or currencies are rejected by existing replay.
- Commission execIds with absent/unsupported revision suffixes are additionally
  BLOCKED, including an orphan `.02` that must not masquerade as an unrelated fee.
  Execution revision/family checks remain the existing reducer's responsibility.
- `observed_fee_total` sums only associated supported shortest-round-trip native
  decimal representations using Decimal arithmetic. It is an **observed subtotal**,
  which can cover only some fills; it is neither exact financial booking nor an
  upper bound. Original float bits remain private. No observed fees means None.
- `final_fee_total` and `all_fill_fee_upper_bound` are always None. There is no
  Fixed/Tiered inference, fee-category default, timeout-to-zero, finality inference
  or release from a later fee. M3's existing FeeCoverage/FeeDetails requirements
  cannot be satisfied by this subtotal or by a reconciliation report.

## Findings, uncertainty and authority

The frozen version-1 report separates evidence, identity, observed fills,
cumulative compatibility, commission association, remainder, history, status,
price semantics, fee finality, reservations and later SELL eligibility. Existing
`AdmissionOutcome` is reused. Individual supported observation dimensions can
be CONSISTENT_UNVERIFIED; the overall report cannot establish completeness or
permission and remains INDETERMINATE, BLOCKED or INVALID (in that precedence
order from least to most severe). Missing findings never become positive checks.
Public serialization validates bounded closed enum diagnostics. Boolean use raises.

History completion and freshness are distinct: the unchanged journal tests the
supplied coverage bounds and original acquisition expiry. Even fresh internally
consistent coverage claims retain independent-verification UNKNOWN. A query End
is not a global history barrier or commission-finality certificate. Reopening
never refreshes acquisition time. An unknown transmission claim stays unchanged;
even a NOT_SENT claim with contradictory executions remains that supplied claim,
with BLOCKED evidence, not an upgraded transmission fact.

All authentication, funding, identity admission, execution, trading, SELL,
reservation-release, history-verification, inventory and settlement permission
flags are permanently false. Reports cannot be consumed as OneTimePermit and
are never inputs to a trading issuer. An INVALID read cannot verify retained
amounts, but still explicitly requires keeping external reservations in place.

## Remaining Native Settlement / Reservation Release Gap Matrix

| Observed situation | Present assessment | Missing fact or accepted contract before any later SELL/release |
| --- | --- | --- |
| Entire original BUY quantity observed | Quantity coverage can be consistent; actual remainder/history still unverified | Independently authenticated complete execution and order history; accepted inventory transfer |
| Partial BUY | Exact observed subset and arithmetic unobserved quantity | Missing executions, order remainder and correction coverage; no inferred fill |
| Unknown BUY remainder or terminal status only | INDETERMINATE; no shares created | Independently supported final order disposition and complete history |
| Missing, delayed or orphan commission | Missing/association gaps remain explicit | Exact associated charges, exhaustive fee coverage, correction/finality decision |
| Conflicting execution/fee or unsupported revision | BLOCKED; raw evidence retained, usable totals suppressed | Reviewed correction resolution; no overwrite/replacement/additive correction |
| Known other orders reserving shares | BLOCKED in optional SELL diagnostics | Complete account-wide reservation ownership and current unreserved inventory |
| External sale or position adjustment | Known activity BLOCKED; absent/unknown declarations remain unverified | Independently complete external activity and recovery reconciliation |
| Insufficient/unverified ownership | Known insufficiency BLOCKED; unverified ownership never passes | Authenticated current owned shares, conservative whole-share availability |
| Fresh separate SELL consent | Always required; no consent input is accepted as authority here | Independent exact SELL approval and accepted issuer/revocation design |
| Settled cash, shares and fee obligations | Unknown; no implicit settlement timing | Separately accepted inventory, funding, fee and recovery contract |
| Reservation release | Full supplied cash/share/fee claim retained | Accepted atomic local booking/release rules plus independently verified obligations |
| Restart, clone or rollback | Existing local replay/lease only | Account-wide fencing and accepted real recovery contract; no remote exactly-once claim |

Module 4's separately initialized synthetic SELL baseline remains unchanged.
Fully observed BUY plus a consistent optional ownership claim never implements
BUY-to-SELL transfer. External-activity False, source hashes, matching identifiers
and coherent fixtures are not authentication. These architecture decisions remain
open; this implementation stops at diagnostics rather than changing the accepted
financial/execution contracts.

## Persistence, verification and audit boundary

The original journal performs replay of every committed prefix and verifies the
checkpoint. Interrupted appends fence their writer; process death before/during
commit leaves the old prefix, while death after commit leaves the committed one.
Projection reopens that actual state, never a cached post-send guess. Corrupt,
truncated, missing, wrong-registration and tampered sources fail closed without
repair. SQLite has no atomicity with Broker network transmission. No Broker
requests, automatic retry, reconnect, cancellation, rearm or release are added.

`tests/test_ibkr_native_reconciliation.py` contains fictional SDK-shaped cases
and pinned SDK/FakeSocket Classic/Protobuf integration. Reuse the existing fixture
runner rather than adding another SDK stage or decoder verifier:

```sh
.venv/bin/python -I -B tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient' \
  tests/test_ibkr_native_reconciliation.py
```

The six SDK cases explicitly skip in ordinary pytest without that opt-in fixture;
a skip is not a pass. Recorded verification uses all fixtures under OS network,
credential-access and unnecessary-write denial, with isolated Python and a scrubbed
environment. The SDK source manifest and protobuf versions are checked unchanged.
Exact final commands, counts, OS denial probes and logs are in `PROGRESS.md`.
No independent security acceptance is claimed. Local implementation is prepared
for an independent Astra High audit; push/PR/merge are not authorized here.
