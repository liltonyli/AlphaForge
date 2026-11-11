# ADR: isolated Paper execution funding budget

- Status: core design passed independent Astra High review (operator-reported);
  targeted workflow correction pending re-review. No implementation approval.
- Date: 2026-11-10.
- Baseline: merged main `bc52abee8a42f4c5b9ab3db456d0631fd7db76ff`.
- Architectural feasibility verdict: **NO-GO on currently documented evidence**.
- Scope: documentation only; no implementation, credential access, Broker request,
  execution, spending, push or merge authority is granted.

## Context and decision

The deployment is one trusted Mac, one operator, one Alpaca Paper account, one
controlled execution process and one canonical local SQLite database. Trusted
Python and local storage are assumptions, not adversarial security boundaries.
Other clients, account recreation and restored database copies invalidate the
supported ownership context; a local lease does not fence them at the Broker.

Preserve [Contract A and Contract B](FINANCIAL_TRUST_CONTRACT.md) unchanged:

- A: `settled_unlevered_available_cash`, based on
  `independent_settlement_record`. `financial_evidence.validate_funds()` requires
  complete coverage, all eight obligation/reservation fields explicitly zero,
  account-capture binding, distinct source-author/reviewer claims and freshness.
  Its successful result is still unauthenticated and non-authorizing.
- B: `paper_simulated_spending_cap_v1`. Its report remains a pure consistency
  result, never FundsEvidence, approval, a permit or permission to trade.

Official Paper documentation describes simulated balances and fills, not actual
exchange settlement [S1]. Account cash and buying-power definitions do not supply
an independent settlement record or an exhaustive liability attestation [S2, S3].
Activities are historical observations; the query can omit charges not yet
created [S4, S5]. Therefore A cannot currently be fulfilled from the documented
Paper interfaces. This is an evidence/semantic insufficiency, not proof that no
additional authoritative source could ever exist. A successful GET cannot by
itself establish a missing completeness guarantee.

Recommend **deferring Paper execution pending defensible evidence**. Retain
`paper_execution_budget_v1` as a separately named candidate with the conditional
specification below. This ADR alone grants no implementation authority. Use the
three approval stages below: implementation-dependent results gate execution,
not permission to write a separately approved implementation. Paper execution
remains NO-GO until every applicable execution requirement passes independent
verification and separate explicit operator authorization is obtained.

## Alternatives considered

| Alternative | Decision |
| --- | --- |
| Keep A as the only funding gate | Safe denial, but documented Paper evidence cannot meet it. Preserve this behavior for existing callers. |
| Convert B into execution authorization | Reject: arithmetic consistency does not establish provenance, complete liabilities, consent or dispatch safety. |
| Introduce an isolated Paper funding contract | Suitable semantic separation in principle; not yet feasible for positive admission because liability evidence remains incomplete. |
| Defer execution pending better evidence | Recommended now. Keep observation and offline work available without granting authority. |

## Evidence feasibility matrix

Paths below are relative to `src/alphaforge/paper/`. API availability describes
documentation, not a real-account verification. Hashes bind content, not truth.

| Requirement | Existing source / reusable code | Paper provision and independent completeness | UNKNOWN and required behavior |
| --- | --- | --- | --- |
| Account UUID, USD, restrictions, Paper origin and credential context | `paper_identity.load_identity()`; `alpaca_readonly._account()`; `live_get_session.SingleMacPaperGETSession.collect/_verify()` | Account endpoint and separate Paper keys/origin are documented [S1, S3]. Owned TLS acquisition can establish origin when actually validated; a caller stamp cannot. | U2: actual account/pin/key binding and account-recreation detection unverified. Missing facts deny; identity/origin conflicts block. Never try live credentials or fallback. |
| Cash and capacity without leverage | `AccountView`; `alpaca_readonly._account()`; `paper_spending_cap.assess_paper_spending_cap()` | Cash, buying power, non-marginable buying power and multiplier are documented [S2, S3]. None is a settled-cash or complete-liability certificate. | U2: actual fields and supported numeric domains unverified. Missing capacity denies; negative/invalid values reject. Multiplier never increases the cap. |
| No remote positions or open orders | `AlpacaPaperReadOnly.read_positions/read_orders()`; `OrdersQuery(OPEN)` | Endpoints provide observations. Bounded unfiltered traversal and account brackets are reusable; identical brackets are not an atomic account cut. | U3: actual pagination/currentness and supported quiescent collection unverified. Any position/order blocks; incomplete traversal or concurrent change denies. |
| Pending transfers | `AccountView.pending_transfer_in/out`; `consume_financial()` | Named account fields are documented [S2, S3], but actual Paper availability and exhaustive applicability are not established here. | U1/U2: missing is UNKNOWN, never zero. A positive observed amount blocks even if other coverage is absent. |
| Gross pending adjustments | `AccountView.intraday_adjustments`; `PaperActivityCoverage.pending_adjustments` | A signed intraday adjustment is observed, not a gross pending-obligation inventory. Historical activities do not supply that guarantee [S3-S5]. | U1: no complete source established. Zero net adjustments cannot prove zero gross obligations; deny. |
| Existing fees and full candidate fee allowance | `financial_evidence.validate_fees()`; `AccountView.accrued_fees/pending_reg_taf_fees` | Named fee fields and Paper omissions are documented [S1, S3]. They do not establish every pending charge or a complete candidate fee policy. | U1/U4: positive pending fees block; absent/zero fields do not certify completeness. No blanket zero fee inference or invented buffer. |
| Other order/account liabilities and unresolved activity | `PaperActivityCoverage`; `_activity_coverage()`; `consume_financial()` | OPEN orders and activity records supply facts, not an exhaustive current/future-posted liability attestation [S4, S5]. | U1: no authoritative coverage source/cut established. Missing other liabilities or unresolved-activity status denies. No signed netting. |
| Canonical local inventory/reservations/recovery | `local_inventory.inspect_local_inventory()`; `InventoryExpectation`; `storage.StateStore`; `DurableExecutionCore.open_pinned()` | Independently checkable locally under the canonical writer lease, relative to externally retained pins. This does not prove remote account exclusivity. | U5: real registration/bootstrap and pin-update lifecycle not established. Missing/stale pins deny; rollback, corruption or conflicting ownership reject/fence. |
| Current account and policy revisions | `ExecutionOpenAnchor`; `StateStore.assert_revision()`; `PaperSpendingPolicy`; owner epoch and policy version | Local revisions are verifiable under ownership. No common Broker account/order/position revision is established by these observations. | U3/U5: do not invent a Broker sequence. Recollect/revalidate or deny on change; bind a protected current local policy and revocation state. |
| Freshness, provenance and market eligibility | owned GET receipt replay; `MarketEvidenceClient`; `readiness.assess_readiness()` | Receipt timing and bytes can be checked. Owned market collection currently uses `SessionClockBasis.UNVERIFIED`; SIP entitlement is account-specific [S1]. | U2/U6: real clock bounds, asset fields, non-delayed SIP and acquisition provenance unverified. Unknown or expired evidence denies; IEX cannot satisfy SIP. |

## Candidate semantics and positive-admission prerequisites

The candidate means only a conservative, explicitly approved **simulated spending
budget** for one whole-share BUY, simple Limit/DAY order, extended-hours=false,
within SPY, QQQ, NVDA, AMD or MSFT and the unchanged risk policy. It proves neither
real settled funds nor live performance. No sale proceeds, margin capacity,
future fill, rebate or expected deposit can fund it.

All prerequisites are conjunctive; today they are not all satisfiable:

1. Independently owned acquisition establishes fixed
   `https://paper-api.alpaca.markets`, exact account UUID, Paper credential context,
   ACTIVE USD eligibility and all restrictions. Market data retains its existing
   fixed market-data origin. No caller-selected URL or live fallback is allowed.
2. Complete unfiltered OPEN orders and positions are empty. Current canonical
   inventory has no outstanding/unresolved orders, cash/fee/share reservations or
   pending adjustments; recovery is complete and Kill Switch is initially ON.
   Non-atomic collection requires explicit policy acceptance and currentness
   checks; account bracket equality never becomes atomicity proof.
3. An authoritative Paper-specific source establishes complete gross pending
   transfers, adjustments, existing fees, order obligations and other liabilities,
   all zero, and unresolved activity=false, through the entire acquisition span.
   Its publication delays/corrections and completeness cutoff must be documented.
   This source is currently unavailable (U1). Operator declarations cannot supply it.
4. A complete, applicable, current reviewed fee policy passes unchanged
   `validate_fees()` for COMMISSION, SEC, TAF, CAT, ROUTING and OTHER, including
   documented zero-category rationales. Reserve the entire intent fee budget,
   which must cover the calculated bound; do not replace it with the estimate.
5. Exact bounded Decimal arithmetic uses the existing isolated context and ticks:

   ```text
   H_B = floorCent(min(explicit_budget, paper_cash, paper_buying_power))
   H   = min(H_B, floorCent(non_marginable_buying_power))
   R   = ceilCent(whole_share_quantity * limit_price + full_intent_fee_budget)
   R <= H
   ```

   `H_B` is B's reusable calculation; the additional candidate cap does not change
   B. All capacities must be observed and valid. A positive account multiplier
   is not authority to borrow. The explicit positive cent budget has no default,
   fits the unchanged risk-policy cash budget and is approved for this attempt.
   It is separate from USD 2,000 research capital and the development budget;
   no spending is authorized. Existing `check_projection()` must also pass.
6. Existing asset, tick, SIP, session/calendar, risk, freshness, collection-span
   and deadline checks pass with independently established clock bounds. No
   evidence interval may be rewritten to fit a deadline.
7. Policy approval is separate from observation: a protected current local policy
   records version, approval, effective/exclusive expiry and revocation. A name,
   digest or caller-supplied `approved=True` is insufficient authority. Single-user
   control needs no identity service, but source and review provenance must remain
   distinguishable; legacy review records do not authenticate either.
8. Bind the exact environment/broker/account, credential incarnation, request,
   budget, fee/risk policy, captures, coverage, canonical DB/path/pins, owner/epoch,
   account revision, journal/checkpoint and all expiries. Revalidate actual current
   inputs under the same owner at consumption, not a replayed report.

These are necessary funding prerequisites, not a permit. Funding admissibility
must not itself rearm, reserve an order, dispatch or certify reconciliation.

## Isolation, lifecycle and unchanged security invariants

A future implementation must use a distinct exact runtime type and semantics
version for Paper funding. Do not cast it to `FundsClaim`, `FundsEvidence` or B's
report. Its consumer is explicitly Alpaca-Paper-only, with no generic
broker-authorized flag or live/IBKR conversion. Unknown brokers, versions and
subclasses reject. A future live or IBKR authorizer must reject this type; there
is no such authorizer to test at this baseline. Changing strings/hashes cannot
create registry membership or broaden the capability.

Separate the stages and reuse their existing safety behavior:

1. **Observation:** owned acquisition retains original bytes/request/time and
   validates account identity. No approval is created.
2. **Policy approval:** applicable current funding/fee/risk policy is checked.
   No operator order consent is inferred.
3. **Authorization:** after funding and other prerequisites, reuse the Owner
   challenge/confirmation scope and single-use registry-backed permit. Human
   confirmation is outside the writer lock; any scope change/expiry invalidates it.
4. **Dispatch:** reuse canonical prepare/authorize/dispatch, risk reservations,
   journal barriers and G Stop/handoff arbitration. Stop before admission means
   no send; admission first means potentially sent even if no reply is retained.
   No I/O/callbacks under G; preserve existing lock ordering and final checks.
5. **Reconciliation:** observe Broker lifecycle separately, validate execution/fee
   facts, then apply through the existing durable accounting path. A successful
   POST, GET or terminal status does not itself release reservations or prove funds.

Keep startup/restart killed, old permits invalid, stable intent/client IDs and
idempotency keys, no blind resend after uncertainty, and reservations retained
until justified accounting. A 404 is not proof of no prior send. Kill Switch does
not cancel an already-open Broker order. Failed Stop persistence cannot report
success. No exactly-once remote execution or cross-host fencing is claimed.
Credentials/raw private responses stay out of public diagnostics and Git.

## Fail-closed outcomes and independent rejection criteria

Outcome precedence: INVALID > BLOCKED > UNKNOWN > funding prerequisites met.
UNKNOWN corresponds to existing INDETERMINATE where appropriate. No outcome is
execution authority. Positive arithmetic must not mask missing evidence.

- **INVALID:** malformed types, floats/nonfinite/unsupported precision, forged or
  inconsistent request/capture graphs, impossible/future time bounds, corrupted
  history or modified report content. Reject; fence the owner where state integrity
  or chronology is affected, using existing behavior.
- **BLOCKED:** nonzero exposure/liability/reservation, wrong account/environment,
  unsupported order, stale/expired/revoked policy or evidence, Stop, unfinished
  recovery, insufficient budget/fees, risk/session/SIP conflict. No new dispatch.
- **UNKNOWN:** absent coverage/amounts, unverified acquisition or reviewer identity,
  incomplete pagination, unknown clock relation, unsupported fee applicability or
  no authoritative liability cutoff. Deny admission; never fill gaps with zero.
- **After possible dispatch:** transport failures, ambiguous replies or inconsistent
  Broker facts preserve uncertainty/reservations, enable the existing stop/fence
  and require recovery. Do not translate them into a fresh NOT_SENT attempt.

Independent review must reject any design that can authorize using only an empty
activity page, matching hashes, an operator checkbox, a zero net adjustment, a
small budget or a fresh account assertion. Future acceptance must independently
test those negatives, cross-account/DB/broker replay, policy revocation, permit
reuse, expiry under lock contention, both Stop race winners, interruption at each
durable boundary, duplicate fills/fees and repeated restart without a new POST.

## Why a smaller bounded fallback is not admitted

One BUY with a limit and full fee allowance can bound its own modeled incremental
obligation by R, subject to valid fee/execution semantics. It cannot bound unknown
pre-existing obligations L: `R <= H` does not establish `R + L <= H` without a
defensible bound on L. Empty positions/orders, no recent activities, a freshly
created account or sole local-process ownership do not provide that bound under
the documented interface. Account creation history and Broker administrative
changes are not independently controlled by the local writer lease.

An authoritative finite upper bound could justify examining a different profile
in a later ADR. No such bound is established here; inventing a reserve/buffer or
letting an operator accept unknown liabilities would weaken the required gate.
Fixed Paper origin protects against live-capital transmission, but does not meet
the separate obligation to block uncertain simulated exposure/liabilities.

## Minimum future implementation surface and unresolved requirements

No new risk engine, ledger, execution state machine, transport stack, service,
database or dependency is justified. Only after Stage 2 implementation approval:

- Add a narrow distinct funding contract/consumer, reusing
  `financial_evidence.validate_fees()`, B's arithmetic/currentness patterns and
  `risk.check_projection()`; leave A/B validators and existing profiles unchanged.
- Reuse `live_get_session.collect/_verify()` and actual acquisition facts. Extend
  only for a specifically established source; more historical fields alone do
  not resolve U1. Reuse local inventory and pinned writer acquisition under one lease.
- Add an isolated real-Paper admission integration for `readiness`, Owner Session
  and `coordination`; never remove SYNTHETIC checks from existing offline profiles
  or manufacture A FundsEvidence to satisfy readiness. Preserve all non-funding gates.
- Reuse `guarded_http._GuardedAdapter._admit_handoff()`, `StateStore.append()` and
  versioned replay. `PaperOrderHTTPTransport.exchange()` remains disabled today.
  Real wire admission requires separate review, not a public enable switch.
- Reuse reconciliation/recovery validators and canonical accounting; complete the
  actual execution/fee mapping before a real attempt. Currently
  `http_coordination._HTTPAdapter._apply_response()` quarantines financial terminal
  outcomes, and `ControlledRecoveryGET` is synthetic, not durable real recovery.

Every applicable U1-U7 requirement must close before execution GO; the stages
below distinguish pre-implementation evidence from implementation-dependent results:

| ID | Required closure evidence | Current state |
| --- | --- | --- |
| U1 | Official Paper-specific exhaustive liability source or guarantee, exact field applicability, gross-obligation semantics, delay/correction rules and coverage cutoff; independently bound observations of every required zero | Not established; primary feasibility blocker. A sample GET cannot establish the guarantee. |
| U2 | Separately authorized real GET compatibility and reviewed account/pin/credential/provenance binding, including capacity fields and account recreation | UNKNOWN; no account/credential inspected. |
| U3 | Verified unfiltered order/position traversal, pagination, quiescent collection/currentness and handling of external account changes without inventing atomicity or a Broker revision | UNKNOWN in real Paper. |
| U4 | Complete applicable Paper fee policy, source/review identity, versions and revocation; all six categories justified and full fee allowance reserved | Not established for the real account. |
| U5 | Actual canonical DB registration, independent pin lifecycle, policy approval/revocation and same-owner currentness handoff | Offline components exist; real operating integration unimplemented. |
| U6 | Actual SIP entitlement, asset/tick eligibility and justified Broker/local clock relation within existing freshness/session bounds | UNKNOWN; Paper-only IEX entitlement does not suffice [S1]. |
| U7 | Independently reviewed real Owner admission, scoped wire handoff, execution/fee accounting and durable real lookup/reconciliation/restart lifecycle; negative/crash verification | Unimplemented as a real execution path; offline tests are not Broker validation. |

## Approval stages

### Stage 1: architecture and implementation feasibility

ADR design review PASS does not authorize implementation. U1 must have a
defensible, obtainable authoritative liability-coverage source satisfying the
unchanged completeness requirements. Verify all other applicable pre-implementation
assumptions in U2-U6, including source applicability and operating constraints;
do not require as-yet-unwritten integration to produce runtime acceptance results.
Contract A/B and execution security boundaries remain unchanged. If U1 is
unresolved, implementation authorization stays **NO**.

### Stage 2: bounded implementation authorization

Only after pre-implementation evidence and design prerequisites are independently
accepted may the operator explicitly approve a narrowly scoped implementation.
Before that approval, U5/U7 must have explicit, independently accepted testable
acceptance plans covering integration, execution accounting, financial consistency,
negative cases, crash recovery and runtime verification. Their implementation-dependent
runtime results are required at Stage 3, not before writing the implementation.
Implementation authorization never grants Paper POST authorization. Actual GET
access also continues to require separate authorization.

### Stage 3: execution and release authorization

Before the first real Paper order, all applicable U1-U7 runtime requirements must
pass: end-to-end execution, financial consistency and recovery require independent
verification, and genuine Broker compatibility must be verified. Kill Switch,
idempotency, reservations and uncertainty handling must remain effective. A separate
explicit operator authorization for the specific Paper order is mandatory;
implementation approval and passing tests cannot substitute for it. Release
authorization likewise requires all applicable acceptance evidence and explicit
operator approval. Paper execution remains **NO-GO** until all required execution
conditions are satisfied. No Broker validation or runtime acceptance is claimed here.

Next step: targeted independent Astra High re-review of this workflow correction
only. The core financial and architectural decisions are unchanged. No
implementation or execution authorization is claimed.

## References

Repository links identify reusable contracts, not approval of future changes:

- [Financial claims and fee/funds validators](../src/alphaforge/paper/financial_evidence.py)
- [Contract B and coverage validator](../src/alphaforge/paper/paper_spending_cap.py)
- [Owned GET and financial consumer](../src/alphaforge/paper/live_get_session.py)
- [Readiness](../src/alphaforge/paper/readiness.py),
  [Owner Session](../src/alphaforge/paper/owner_session.py),
  [coordination](../src/alphaforge/paper/coordination.py)
- [Pinned storage](../src/alphaforge/paper/pinned_storage.py),
  [local inventory](../src/alphaforge/paper/local_inventory.py),
  [SQLite](../src/alphaforge/paper/storage.py)
- [Stop/handoff](../src/alphaforge/paper/guarded_http.py),
  [HTTP integration](../src/alphaforge/paper/http_coordination.py),
  [disabled transport](../src/alphaforge/paper/order_http.py)
- [Reconciliation](../src/alphaforge/paper/reconciliation.py),
  [recovery observation](../src/alphaforge/paper/recovery_get.py),
  [durable execution](../src/alphaforge/paper/durable_execution.py),
  [canonical accounting](../src/alphaforge/paper/core.py)

Official public documentation reviewed 2026-11-10; no API request was made.
Documentation is not evidence of actual account state:

- S1: [Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading)
- S2: [Trading Account](https://docs.alpaca.markets/us/docs/account-plans)
- S3: [Get Account](https://docs.alpaca.markets/us/reference/getaccount-1)
- S4: [Account Activities](https://docs.alpaca.markets/us/docs/account-activities)
- S5: [Retrieve Account Activities](https://docs.alpaca.markets/us/reference/getaccountactivities-2)
