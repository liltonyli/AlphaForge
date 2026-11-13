# Offline IBKR execution evidence and admission contracts V1

Base: `92973e611073e55c853f72585c8a70f28d8457e2`.

This is a Phase 1 offline claim-consistency foundation. It does not enable
orders, cancellation, connections, permit issuance or an authorization launcher.
Paper identity admission, positive funding admission, Paper Execution and Live
Trading remain **NO-GO**. The independent simulated funding contract remains
conditional; this implementation does not resolve its external evidence blockers.

## Interfaces and reuse

- `ibkr.execution_evidence` contains frozen, versioned, private-repr records.
- `ibkr.execution_admission.assess_execution_admission(candidate, evidence,
  policy, evaluated_at=...)` is deterministic and pure. It neither reads clocks
  nor acquires evidence, storage ownership or permissions.
- `budget_context_sha256(candidate, policy)` binds actual typed candidate and
  policy content for fee coverage. It is not an authenticity or approval check.
- Existing `financial_admission.validate_contract` supplies closed runtime graph
  validation, exact types and numeric bounds. Constructors and nested types are
  rechecked at evaluation; frozen records are not a trust boundary.
- Existing AdmissionOutcome/AdmissionCode, FeeCategory, OrderIntent, PaperLimits,
  Holding, Quote, isolated Decimal arithmetic, content hashing and
  `risk.check_projection` are reused unchanged. No second risk engine, ledger,
  state machine, Collector, Bridge, Runtime, Wire or reconciliation is introduced.
- Contract A, Contract B, Alpaca funding, fake-only execution protections,
  DurableExecutionCore, SQLite, Kill Switch and acquisition remain unchanged.

## Evidence and trust

Every evidence node carries version, unique evidence ID, acquisition interval,
exclusive expiry, source reference/hash, SDK version and exact binding. Binding
includes account, session, nonzero clientId, owner/epoch, lease epoch, database
identifier/revision and policy version. These are supplied claims, not acquired
leases, database pins, authenticated source identities or revocation checks.

The separate source kinds are BROKER_OBSERVED, OPERATOR_ATTESTED,
LOCAL_PERSISTED, SYNTHETIC and UNSUPPORTED. Session environment/account/settings
confirmation is an operator attestation. Reservations are local persisted
claims. Account identity, eligibility, contracts, financial observations, order
inventory, liability coverage, fees, positions and quotes require broker-origin
claims or explicitly synthetic fixtures. Wrong-role substitution blocks;
unsupported origin is incomplete. Mixed synthetic and non-synthetic graphs block.
Even correctly labeled BROKER_OBSERVED material is **not authenticated** here.

The schema does not imply TWS actually supplies every required field. In
particular, borrowing-disabled status, exhaustive liabilities, share availability
and all-fill fee bounds lack an independently established acquisition authority
at this baseline. Unsupported fields must remain None/UNSUPPORTED; a boolean,
source label, hash or operator statement cannot fill that gap. `managedAccounts`
equality does not independently establish Paper identity or execution eligibility.

Native contract identity includes conId, symbol, secType, currency, exchange,
primaryExchange and multiplier. Native financial tag/currency/value triples keep
`TotalCashValue`, `BuyingPower` and `NetLiquidation` meanings separate. They are
not settled cash, an independent liability certificate or permission to borrow.
The original values and provenance are not rewritten. No raw broker material is
read, imported or displayed by these modules.

## Supported simulated scope

The separately named semantics is `ibkr_paper_simulated_budget_v1`; it cannot
satisfy A, B or Alpaca execution admission. No caller-supplied report is consumed
by an execution path.

- One Paper/USD whole-share BUY or SELL, simple LMT/DAY, outsideRth=false.
- Candidate must be in the unchanged risk universe/policy; exact SMART/STK/USD
  contract with supported primary exchange and explicit empty STK multiplier.
  Eligibility and a positive price increment are required, not inferred.
- BUY requires zero existing position. SELL permits only the candidate's
  independently attributed, supported whole-share ownership. The position node
  asserts all positions are covered and explicitly declares other positions
  absent: other holdings are outside this profile. Missing absence is unknown.
- Complete all-client/account order inventory with an end marker, no orders or
  unresolved activity. Empty orders are not evidence of complete liabilities.
- Complete local inventory/recovery; cash, fee and share reservations explicitly
  zero; other-contract share reservations explicitly absent; no unresolved local
  activity. This deliberately avoids interpreting how
  broker buying power overlaps local reservations. Nonzero reservations block,
  not subtract/net; contradictory total/free/share claims are INVALID.
- Complete restrictions/eligibility, no restricted account, borrowing disabled
  and borrowed cash explicitly zero. Unknown leverage does not pass.
- Liability coverage contains the entire evidence collection interval and an
  explicit cutoff no later than source completion. Gross transfers, adjustments,
  order obligations, existing fees and other liabilities are explicitly zero.
  Missing coverage never means zero. Coverage flags remain unverified claims.
- Fee scope `ibkr-paper-total-candidate-upper-bound-v1` requires all six existing
  fee categories, unique explicit bounds, applicability explanations and coverage
  of every possible partial fill. This is a total-candidate bound contract, not
  an implemented IBKR fee schedule. Missing categories/bounds or all-fill coverage
  are incomplete; unsupported schedules or insufficient fee budget block. Each
  bound is rounded upward to cents before summation; documented zeros are claims.
- Quotes require exact contract, positive non-crossed bid/ask, a fresh event
  time and explicit non-delayed/regular-session claims. No SIP/Alpaca source
  assumption is translated into IBKR authority.

With all claims otherwise supported and consistent:

```text
cap = floorCent(min(explicit_simulated_budget, observed_USD_cash, buying_power))
BUY cash reservation  = ceilCent(quantity * limit_price + full_fee_budget)
SELL cash reservation = ceilCent(full_fee_budget), plus the candidate shares
cash reservation <= cap; full_fee_budget >= sum(ceilCent(category_upper_bound))
```

The unchanged risk projection additionally checks notional, exposure, equity and
share limits. It runs only after all evidence checks pass. SELL proceeds, margin,
future fills and rebates never increase capacity. NetLiquidation is used only
for the existing risk equity check. Amounts remain exact bounded Decimal values;
floats, negative/NaN/infinite values and bool-as-number inputs are INVALID.

## Time, bounds and outcomes

Aware UTC timestamps are required. Source start <= completion <= evaluation;
completion precedes exclusive source expiry. Future or reversed clocks are
INVALID. Freshness uses the earlier of policy max age and risk max state age,
measured from original acquisition start (and quote event time). Age/expiry
boundaries are exclusive; global collection-span equality is allowed. Maximum
age is five minutes, maximum collection span thirty seconds. The policy must
explicitly accept non-atomic observation; matching account values are not an
atomic financial cut. All inputs must be recomputed at each evaluation time.

Strings are printable bounded ASCII, nonempty except the explicit native STK
multiplier; collections have at most 32 elements. Bindings/evidence IDs are
bounded to 128 characters; provenance hashes are exact SHA-256 strings. Duplicate
evidence IDs, order identities, fee categories or managed accounts are INVALID.
Unsupported schema versions and exact-type violations are INVALID, never coerced.

Precedence: INVALID > BLOCKED > INDETERMINATE > CONSISTENT_UNVERIFIED.
Known restrictions/nonzero obligations block even when another input is missing.
Computed amounts in an incomplete/blocked report are provisional diagnostics.
CONSISTENT_UNVERIFIED means only internal consistency of supplied claims.

Every report permanently exposes `execution_authorized=false`,
`trading_authorized=false`, `identity_admitted=false`, `funding_admitted=false`
and `authenticated=false`. Boolean use raises. `to_json()` is redacted: no
identifiers, paths, source strings, hashes, balances or monetary amounts. The
private in-memory report retains input digest, arithmetic and evaluation bounds;
neither the private report nor its JSON is an importable permit or replay token.

## Remaining external blockers

No Paper identity authenticator, current policy/revocation authority, complete
liability source, authenticated ownership/availability proof, applicable reviewed
IBKR fee schedule, trusted quotation/session source or physical broker ownership
is implemented. No proof is made against malicious in-process Python or cloned
local state. Synthetic fixtures and correctly attributed source claims cannot
resolve these blockers or produce positive funding admission.

The prior scoped snapshot/accepted evidence milestone remains observational. Its
COMPLETE/MATCH results cannot satisfy execution authority. This work grants no
new broker scope or spending, and does not change the research/development budgets.
