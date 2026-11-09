# Financial trust contracts — offline Paper spending cap

## A and B are distinct

| Contract | Meaning | Existing execution admission |
| --- | --- | --- |
| A: `settled_unlevered_available_cash`, basis `independent_settlement_record` | Independently attributed net settled-cash claim, with the existing strict coverage, obligation, review and freshness rules | Unchanged; current financial validators establish claim consistency, not authenticated settlement |
| B: `paper_simulated_spending_cap_v1` | Conservative arithmetic limit for one hypothetical Alpaca Paper BUY Limit/DAY intent, given complete, consistent caller-supplied claims | No admission, readiness conversion, permit or execution integration |

B is a simulated spending limit. It is not actual settled funds, authenticated
reviewer approval, approved live financial evidence, or permission to send an
order. Passing B as FundsEvidence is a type error; labeling a FundsEvidence or
FundsClaim with B's semantics cannot satisfy A. Existing informational READY,
SYNTHETIC execution admission, SIP requirement and disabled HTTP remain unchanged.

## Public contracts

`paper.paper_spending_cap` defines frozen, explicitly versioned
PaperSpendingPolicy, PaperSpendingInputs and PaperSpendingReport records.
`financial_admission` supplies consistency outcomes and closed runtime-schema
validation; despite its name, it implements no authenticated admission service.
There is no CLI, I/O, database inspection, registration issuer or authorization
handle. Local Inventory inputs are previously captured claims, not database paths
to inspect.

- `spending_policy_fingerprint(policy)` fingerprints actual typed policy content.
- `assess_paper_spending_cap(request, inputs, policy, fee_policy=..., reviews=...,
  evaluated_at=...)` assesses the supplied claims at an explicit aware time.
- `paper_spending_claims_are_current(report, request, inputs, policy,
  fee_policy=..., reviews=..., evaluated_at=...)` requires independent current
  inputs, validates nested runtime types and reconstructs the full original
  report and a current assessment. A matching stored hash alone is insufficient.

The exact policy includes Paper environment, expected UUID, USD currency,
explicit cent budget, version, effective/exclusive expiry, revocation assertion,
documented ReviewedSource, existing ReadinessPolicy/risk limits, exact request
digest, exact fee-policy digest/version, InventoryExpectation and complete local
evidence digest. The inputs carry their policy fingerprint, actual inventory
registration claim, account/OPEN orders/positions captures, local evidence and a
quotation. They also require an explicit PaperActivityCoverage claim; omitted
coverage defaults to None solely so older callers fail closed with INDETERMINATE.
No old report or call without coverage inherits a positive result.

Policy/request digests bind quantity, symbol, side, limit, full fee budget, DAY,
simple order class, extended-hours=false, deadline and risk-policy version.
Inventory equality binds account/database/path, owner/epoch, journal/checkpoint
pins, revision and registration times. Policy changes require a new fingerprint;
the report also fingerprints all inputs, fee policy and present review records.
These are content consistency checks, not independently established identities.

## Zero-exposure scope

The supported case requires all of the following explicit facts:

- Expected ACTIVE USD account without trading, account, user-suspension or
  transfer restrictions; account record matches its capture and expected UUID.
- Complete account/positions captures and a complete OPEN-order traversal with
  no symbol, side or date filters. No open orders or positions. Existing account
  bracket hashes must agree across the observations. Completeness and hashes
  remain capture claims, not authenticity or atomicity proofs.
- Local inventory and recovery complete, Kill Switch observed enabled, empty
  outstanding/unresolved orders, zero cash/fee/share reservations and no pending
  adjustments. Registration, account, revision and snapshot fingerprint agree.
- Complete, current, account-bound activity/liability coverage with every pending
  transfer, adjustment, existing fee liability, order obligation and other
  liability explicitly zero, and unresolved activity explicitly false.
- Fresh SIP bid/ask quotation for the exact symbol with the existing provider,
  price-basis and non-delayed semantics. It supports shared risk arithmetic;
  this module does not validate asset eligibility or the trading session.
- Supported, complete modeled fees and explicit policy acceptance of a
  quiescent but non-atomic observation collection.

Nonzero remote/local exposure blocks. Missing exposure information is
INDETERMINATE, not zero. Known nonzero local obligations still block when another
field is missing. No hold is netted or subtracted: zero-order/zero-reservation
scope is required instead. No fee, cash, share or reservation state is mutated.

### Explicit activity/liability coverage

PaperActivityCoverage schema version 1 has semantics
`paper_activity_liability_coverage_v1`. It binds expected account, alpaca-paper,
USD, the exact spending-policy fingerprint and actual account-capture fingerprint.
The policy binding transitively includes exact intent, fee policy, risk policy and
local registration. Its covered_from/covered_through interval must contain the
account, orders and positions acquisition intervals. The separately supplied
ReviewedSource retains its own acquisition interval and attributed reference/hash;
coverage cannot extend beyond source completion or into the future. Source
collection duration must fit the global policy limit. This checks consistency
of declared coverage, not actual completeness of broker activity.

Every claim explicitly supplies completeness, unresolved-activity status, pending
transfer-in/out amounts, gross pending adjustments, existing order obligations,
existing fee liabilities, other liabilities, exclusive expiry and revocation.
These nonnegative amounts are scope assertions, never a signed netting formula.
Rebates or signed adjustments cannot be hidden in a zero net value; unsupported
negative values are INVALID. Existing fee liabilities are distinct from the
candidate's prospective modeled fees and full fee budget.

Missing, incomplete, unsupported-version or stale coverage is INDETERMINATE.
Freshness is bounded by covered_from, source acquisition start and explicit
exclusive expiry. Known nonzero obligations, unresolved activity, revocation or
account/environment/policy/capture conflicts BLOCK, even if coverage is also
incomplete. Malformed types, future or reversed clocks are INVALID. Overall
outcome precedence still applies when unrelated fields independently block.

Empty OPEN orders, empty positions, zero local reservations, cash and buying
power do not establish this coverage. The implementation has no real activity
collector or independently authenticated coverage authority. Synthetic zero
claims can support only CONSISTENT_UNVERIFIED. Caller labels, hashes, replayed
registries and completeness flags do not become authenticated provenance.
All actual claim fields participate in report recomputation/currentness; adding
hashes to a mutated claim or omitting it cannot preserve an old report's result.

## Exact arithmetic

All arithmetic reuses the isolated 80-digit Decimal context and existing amount,
quantity and price bounds. Floats, bool impostors, NaN, Infinity, negatives and
unsupported precision are rejected. Limit prices require cents at USD 1 or above
and USD 0.0001 ticks below USD 1. Quantities are positive whole shares.

For otherwise complete, consistent inputs:

```
H = floorCent(min(explicit_budget, observed_paper_cash, observed_buying_power))
R = ceilCent(quantity * limit_price + full_intent_fee_budget)
R <= H
```

The explicit budget must also fit the existing risk policy's cash budget. H is
not called settled cash. Upward cent rounding of R covers sub-cent notional from
sub-dollar limit prices without rounding away an obligation. The report retains
the modeled fee bound separately; R never substitutes that smaller estimate for
the full intent fee budget.

The existing `validate_fees` checks exact account/order/risk-policy binding,
versioned source, review claims, dates, direct-retail standard routing and the
six categories COMMISSION, SEC, TAF, CAT, ROUTING and OTHER. Each explicit
nonnegative per-share/per-dollar/fixed affine bound is rounded upward to a cent
per category, then summed. Fixed terms can represent an explicitly justified
conservative minimum; arbitrary buffers, missing coefficients, per-fill minima,
rebates, unsupported contingent routes or incomplete applicability are not
silently supported. Every zero coefficient/category requires its documented
applicability rationale. No accrued_fees or pending_reg_taf_fees input is used.

The full fee budget must cover the modeled bound. Existing `check_projection`
also checks order notional, symbol and gross exposure, fees, equity floor and
buying power, using the explicit ask and an empty inventory. No second risk engine
or ledger is introduced. Bounds include 4096-character strings, 512-element
collections, 64-bit nonnegative integers and existing Decimal size limits;
oversized records fail closed rather than being truncated.

## Time, outcomes and report integrity

Outcomes have precedence INVALID > BLOCKED > INDETERMINATE >
CONSISTENT_UNVERIFIED. INVALID means malformed/contradictory data; BLOCKED means a
known restriction, binding conflict, revocation, expiry, exposure or risk failure;
INDETERMINATE means insufficient evidence. Consistency requires no findings and
complete computed fields. No outcome represents authenticated or executable
readiness. Reports refuse implicit Boolean use.

Capture stamps must match account/order/position acquisition intervals; record
receipt times belong inside those intervals. Quote event time remains distinct
from acquisition time. Future evidence is invalid. Freshness is measured from
capture start; expiry is exclusive. Policy, deadline, registration, fee policy,
present reviews, source-age limits, quote age and report TTL constrain validity.
Local capture duration must independently satisfy InventoryExpectation's
max_collection_span (inclusive), as well as the global policy collection-span
limit. The original acquisition timestamps are checked, never shortened or
rewritten to make a registration pass. A local overrun BLOCKS; reversed clocks
are INVALID. Registration expiry remains exclusive. Collections exceeding the
global maximum span also block. Coverage's own insufficient duration/freshness
is instead INDETERMINATE as specified above. This is a pure assessment
at caller-provided evaluation time, not a hard real-time publication lease. A
consumer must re-evaluate with current inputs at use; later owner or source changes
can invalidate the snapshot. No local lease is acquired or kept by this module.

Currentness recomputes actual report fields, findings and fingerprints against
independently supplied current inputs and the original evaluation time. Modified
amounts, findings, expiry, nested types or attacker-recomputed digests do not
inherit the original consistency result. Public JSON is sanitized diagnostics,
not a full serialization/import format or replayable authorization. Public
output and repr omit balances, account IDs, paths and raw claim/source material.

## Trust limitations and future authority requirements

All reports permanently expose authenticated=false, approved=false,
execution_ready=false and trading_authorized=false. Source labels, hashes,
synthetic fixtures and separately supplied reviewer names do not authenticate
broker origin, settlement, review identity or independent policy applicability.
A fully fabricated but internally consistent registry can produce only
CONSISTENT_UNVERIFIED. A present revocation blocks; replaying a stale registry
cannot establish authoritative revocation freshness. No signatures or protection
against malicious in-process Python are claimed. IMPORTED_UNVERIFIED remains so.

A future admission authority would need independently controlled acquisition and
review identity, authoritative current policy/revocation versions, account/order
binding, replay resistance, expiry checks at consumption, canonical owner/revision
handoff and explicit acceptance of Paper-specific financial semantics. It must
not accept a caller's stamp/hash, a bare report or informational READY as authority.
It must separately evaluate asset/session/market eligibility, real clock bounds,
current risk, ownership, recovery, Kill Switch and one-time human consent.
None of that service or a real submission path is implemented here. Local file
locks do not provide cross-host fencing; SQLite and broker requests are not one
transaction. Fees/funds for an authentic Paper account remain externally unverified.
