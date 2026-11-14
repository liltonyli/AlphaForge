# ADR: supervised IBKR Paper local exposure proposal

**PROPOSED — NOT ACCEPTED — EXECUTION NO-GO**

- Proposed semantics: `ibkr_supervised_paper_exposure_v1`.
- Base: `00af9783b3a6e38da37cff98b56cc38d964d1d25`.
- Original scope: Phase 1 local documentation only. The subsequent, separately
  authorized M1 offline implementation scope is defined below; it grants no
  financial-policy acceptance, runtime implementation, connection, account access,
  funding permit or order authorization.
- This is a new proposed trust model, not an amendment to the
  [Funding Decision ADR](ADR_IBKR_PAPER_FUNDING_DECISION_GATE.md).

## Context, provenance and decision status

The operator reports these findings from a prior Astra High design review:
design feasibility **CONDITIONAL**; a supervised Paper-only local-order-commitment
model may be defensible; available evidence cannot currently bound account-wide
loss, complete liabilities or final fees; implementation and Paper execution
remain **NO-GO**. These are **operator-provided review findings**, not independently
verified findings of this task. The original design report was not supplied or
independently recovered; its exact wording, revision and acceptance scope are
**INDETERMINATE**. No file path, URL or report hash is invented. This design report
is not assumed to be the unavailable earlier financial audit referenced in the
Funding Decision ADR, and neither report is represented as independently read.

The proposed decision is to consider a separately named, non-authoritative local
commitment measure for supervised Paper V1.0. It must not be called settled cash,
account-wide solvency, a guaranteed loss cap, authenticated financial admission
or an execution permit. Even design acceptance alone would not enable trading.
Current funding gates have **not** been satisfied. All existing contracts,
authorization flags and STOP requirements remain effective until an explicit,
separately accepted architecture decision defines any different profile.

## Proposed V1.0 envelope

All of the following are conjunctive proposed limits, not observed account facts:

- One trusted human operator, one local Mac, one fixed independently established
  IBKR Paper account, one execution process and one canonical SQLite database.
- One supervised round: at most one BUY followed by at most one separately
  approved SELL of that BUY's supported position in the same contract. No second
  round, replenishment, additional entry or automatic rearming.
- Each order has a positive whole-share quantity of at most one, therefore exactly
  one share. A SELL is optional; neither a fill nor a timely exit is guaranteed.
- Only SPY, QQQ, NVDA, AMD and MSFT, subject to verified native contract identity,
  eligibility, USD denomination, exchange and price increment.
- Simple Limit/DAY, outsideRth=false, dispatched only in the verified regular
  XNYS trading session, with reviewed early-close/DST and pre-close cutoffs.
- No leverage, borrowed cash, short selling, bracket/OCA, order modifications,
  autonomous retries, autonomous resubmission or unattended execution.
- Before the first BUY: current verified clean initial account/order state,
  including supported complete holdings, account-wide order visibility and local
  inventory/recovery. This means no positions or existing orders in this proposed
  round, not a certificate that unpublished liabilities are zero.
- Before the SELL: resolved BUY execution, supported ownership/availability of
  exactly the share being sold, no executable BUY remainder or unresolved order,
  and a fresh independent SELL approval and all applicable evidence gates.

An indicative ceiling for B is **USD 2,000 or lower**, subject to independent
review and explicit operator selection. This is a proposed simulated commitment
limit, not independently available cash or authorization to spend. Existing Risk
limits may be stricter and always apply. The USD 2,000 research capital and
USD 300 development budget ceiling over 12 weeks remain separate; spending
permission remains zero. Nothing guarantees IBKR acceptance, fills, settlement,
liquidation or charges within B.

V1.0 must stand on its supervised workflow without developing unattended trading
capabilities. Automated trading is only an **Optional Future Enhancement — version
TBD**; its release, schedule and scope are undecided and not committed here.

## Trust and evidence boundaries

| Class | Proposed inputs / role | What it cannot establish |
| --- | --- | --- |
| A: operator-attested | Intent to use Paper, trusted single operator/Mac, no deliberate outside activity, inspected configuration and willingness to approve one exact order. Record attribution, original observation time, scope and expiry. | An attestation is not authenticated Paper identity, complete liabilities, current order permissions or a fee certificate. Human honesty and host integrity are assumptions. |
| B: locally enforceable and durable | Exact intent, caps, one-round counters, unique idempotency mapping, approval consumption, reservations, owner/epoch, journal/checkpoint pins and STOP state, using existing components after separately approved integration. | Local controls do not fence other broker clients, defeat hostile same-user code, establish remote exactly-once execution or authenticate Broker observations. These are proposed integration obligations, not delivered capabilities. |
| C: independently observed current Broker session | Corroborated Paper account/session identity, permissions/restrictions, supported native contract, non-delayed quotation/session, unfiltered positions/orders, execution and commission identity, account tags, applicable fee evidence and selected-profile financial inputs. Retain acquisition times, scope, cutoffs, versions and source provenance. | Labels such as BROKER_OBSERVED, matching hashes, managedAccounts or a port/prefix alone do not authenticate origin, ensure atomic observations or establish exhaustive coverage. A reviewed acquisition and authentication method is still required. |
| D: unknown / not guaranteed | Unpublished account-wide liabilities, final future charges, external activity between observations, corrections, exchange/broker behavior, account-wide loss and market risk. | Never encode these as verified zero or as proven absent. No local budget or operator approval removes them. |

All observations must retain their own query bounds, acquisition interval,
original timestamps, publication/correction cutoffs, source references/hashes,
software/schema versions and exact account/session binding. Hashes establish
content identity only. Stale, conflicting, unsupported or missing required facts
must fail closed. Currentness, freshness and revocation must be checked again at
the send boundary; no review-time timestamp refresh or fabricated atomic cut.

No-leverage intent is locally enforceable for this round only if owned-share and
BUY principal checks pass. It does not prove that the remote account cannot
borrow. Unknown applicable borrowing/restriction evidence must stop; operator
attestation cannot replace a required Broker fact.

## Explicit differences requiring separate architecture decisions

The existing Funding Decision ADR remains unchanged. The following are proposals
for review, not accepted exceptions or satisfied prerequisites:

| ID | Existing boundary | Proposed difference and required decision |
| --- | --- | --- |
| D1: meaning of the bound | Funding Decision ADR does not admit positive funding without complete required financial evidence. | Consider only a local-order-commitment bound, explicitly abandoning any account-wide loss/final-charge guarantee. Independent review must decide whether that narrower objective is useful and defensible; a local cap cannot satisfy an existing funding gate. |
| D2: account-wide unknowns | Incomplete liabilities and unbounded applicable fees are STOP conditions. | A future separate profile might explicitly accept the existence of unquantified account-wide background risks outside the local measure. This would be a substantive change to the evidence requirement, requiring a separate explicit architecture decision, not a rename or implied waiver. Unknown applicable order-fee coverage and any financial input required by the selected profile remain absolute STOP conditions. No such alternative financial profile is accepted or complete today. |
| D3: reservations and round | Current `ibkr_paper_simulated_budget_v1` requires zero local reservations and unresolved activity; it assesses supplied claims only. | This proposal needs conservative nonzero local reservations and a sequential BUY/SELL round. It cannot be implemented by passing nonzero reservations through that validator, forging zero claims or converting its report into a permit. Any separate consumer/profile needs independent acceptance. |
| D4: fees | Existing IBKR semantics require complete applicable all-partial-fill bounds across all six fee categories. | F and R_exit are explicit local planning reserves, not proven final-fee upper bounds. Accepting any narrower financial meaning would require a separate decision. Arbitrary reserves cannot close missing applicable fee coverage; admission remains NO-GO today. |
| D5: exclusivity and consent | Local ownership cannot fence external clients; existing reports grant no authority. | A trusted single-operator/Mac/process assumption may support a narrower operational model only after review, with verified clean state and ongoing external-activity checks. Per-order human approval is an additional control, never evidence substitution or remote exclusivity proof. |

Contract A (`settled_unlevered_available_cash` /
`independent_settlement_record`), Contract B (`paper_simulated_spending_cap_v1`)
and `ibkr_paper_simulated_budget_v1` are unchanged. Their type, semantics,
coverage, fee and freshness requirements remain intact. No `FundsEvidence`,
READY conversion, positive funding admission or permit is derived from this
proposal. Existing `authenticated`, `identity_admitted`, `funding_admitted`,
`execution_authorized` and `trading_authorized` flags remain false.

## One-shot human approval proposal

A future reviewed approval must display and bind the complete prepared order,
not a generic permission to trade. The immutable binding must include:

- Exact Paper account, authenticated session/environment and connection generation.
- Native contract identity (conId, symbol, secType, currency, exchange,
  primaryExchange, multiplier), BUY/SELL, quantity, limit price and price increment.
- LMT/DAY, outsideRth=false and verified regular-session/cutoff restrictions.
- All applicable fee coverage, fee reserves, exit reserve, B, P and F and the
  candidate's resulting commitment; every applicable Risk limit and risk state.
- Unique intent, durable idempotency key, round identity and BUY/SELL slot.
- Nonzero clientId, durable owner/epoch, lease epoch and canonical database
  identity/revision with externally retained journal/checkpoint pins.
- Exact policy, evidence and software/schema versions, evidence content binding,
  acquisition/freshness bounds, revocation state and a strict approval expiry.

A **30-second** approval lifetime is proposed, subject to independent review,
starting at approval and capped by every earlier evidence/session/policy expiry.
Equality at expiry denies. A reviewed clock relation must prevent wall-clock
rollback extending validity; missing trusted timing blocks. The operator must
actively approve the displayed exact intent through a reviewed local interaction.
A typed phrase alone does not prove human identity against hostile host software.

Consume approval at most once, durably before any possibly executable send.
Account, identity, terms, limits, session, owner, evidence or relevant risk-state
changes invalidate unconsumed approval and require a newly prepared order and
fresh approval. A consumed approval is never revived by restart or journal
replay. A commit failure, ambiguous consumption or uncertain send fences the
attempt. No cached approval, automatic renewal, rearming or autonomous resubmission.
The SELL requires its own fresh approval. Human approval never overrides a failed
financial, identity, risk, ownership, Kill Switch or recovery gate.

## H1: TWS automatic resubmission is a separate execution gate

The operator reports independent Astra High finding H1 HIGH on candidate
`335b14f8df366a31a1d25882b36864a7f0181aef`. Application-level no-retry alone
cannot constrain TWS or Broker behavior. The official
[IBKR ApiSettingsConfig reference](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-settings-config)
defines `maintainAndResubmitOrdersOnReconnect=true` as submitting orders whose
transmission was attempted during a network disconnection. This is TWS behavior,
not a new application call or proof of a Broker duplicate. Disabling this setting
is a necessary proposed control, not a Broker-level exactly-once guarantee; it
does not cancel previously accepted Broker orders or prove that no pending order
can execute. A local Kill Switch/approval expiry cannot retract a delivered order.

Pinned SDK 1052.1 source inspection confirms:

- `ApiSettingsConfig.maintainAndResubmitOrdersOnReconnect` is optional proto3 bool
  field 31, under `ConfigResponse.api.settings` (`api` field 4, `settings` field 2).
- An absent field reads false through the generated getter. Only explicit
  presence and false can support the proposed disabled-state claim; absence is
  UNKNOWN, never evidence of disabled resubmission.
- `EClient.reqConfigProtoBuf` checks `MIN_SERVER_VER_CONFIG=219` and sends a
  configuration request. This source capability does not establish actual TWS
  compatibility or authorize calling it. The official
  [IBKR Setting Management reference](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management)
  describes current-configuration requests and `configResponseProtoBuf` replies.

Static inspection used the existing 235-file manifest and setup pins in
[sdk_source.py](../src/alphaforge/ibkr/sdk_source.py), both matched locally. The
manifest SHA256 is
`247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`;
setup SHA256 is
`ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.
The generated descriptors were inspected without importing an SDK client or
sending a request. These are software/schema facts, not current-session evidence.

Before any future Paper execution admission, a separately reviewed and permitted
evidence path must establish the setting as **explicitly present and false**.
Its evidence must bind the exact TWS instance (process/start identity, build and
endpoint), authenticated session/generation, fixed Paper account, clientId,
negotiated server/SDK version, request/response correlation, configuration version
or source content hash, original acquisition interval and UTC verification time.
Freshness/expiry must be independently bounded and rechecked at admission and
immediately before dispatch. A configuration response alone does not authenticate
its TWS instance or account: that binding requires separate corroboration.
An operator assertion, old screenshot or protobuf default is not a substitute
for separately verifiable current-session configuration evidence.

The [current handshake activation gate](IBKR_HANDSHAKE_ACTIVATION_GATE_V1.md)
forbids `reqConfigProtoBuf`; the scoped read-only acquisition contract does not
supply this configuration proof either. No permitted acquisition/authentication
path for this property is established here. Actual verification is therefore
**UNRESOLVED — EXECUTION NO-GO**, not assumed disabled. Any future read-only
extension requires separate authorization and review. No configuration update,
Read-Only change, TWS connection or Broker request is authorized by this ADR.

Required testable outcomes for a future configuration gate:

| Evidence / event | Required result |
| --- | --- |
| Setting missing, true/enabled, conflicting, stale, unverifiable, unsupported or mismatched to the exact instance/session/account | STOP, no execution admission; never infer false from absence or an unrelated session. |
| Explicit present false, current and correctly bound | Necessary configuration prerequisite only; all financial, identity, approval, Risk and recovery gates still apply. |
| TWS restart, reconnect (including TWS network reconnect) or relevant configuration change | Invalidate previous execution admission and approval binding; fence new sends, retain reservations, require fresh configuration/session evidence and supported reconciliation before fresh approval. No automatic re-admission. |
| Approval expires after a possibly executable send, or Broker disposition is unknown | No second send. Retain the same durable intent/key and full outstanding principal, fees and exit reservations until independently reviewed recovery rules justify changes; reconcile Broker state before any new order. |

Application no-retry, verified TWS disabled resubmission and Broker order-state
reconciliation are distinct controls. None substitutes for the others, and local
idempotency cannot establish remote behavior. All existing absolute STOP conditions
remain effective even when the setting is verified false.

## Non-authoritative local commitment model

Use the existing exact bounded Decimal/rounding conventions, not floats. Propose:

| Symbol | Conservative meaning within this one round |
| --- | --- |
| P | Cumulative reserved BUY principal that is committed or potentially executable, including executed BUY principal still retained for this round. Initially reserve quantity × limit price rounded upward to cents; do not credit a favorable fill or later SELL proceeds to BUY capacity. |
| F | Known BUY and SELL fees already observed plus unreleased unresolved entry/order fee reserves. Before SELL, exit reserves remain in R_exit rather than being double-counted in F. No missing fee becomes zero. |
| R_exit | Separately reserved potential SELL fees, selected before BUY; when SELL is committed, transfer the amount once into F's unresolved SELL component without lowering total reserved fees. |
| B | Explicit operator-selected local simulated budget, at most the reviewed ceiling and any stricter existing Risk cap; no implication of independently available cash. |

```text
P + F + R_exit <= B
```

This candidate condition constrains only recorded local simulated commitments.
It does not cap account-wide loss, final fees/charges, market risk or Broker
liabilities. It is necessary arithmetic, not an admission decision or assertion
that available cash can fund the order. Selected-profile financial evidence,
known applicable fee coverage and all other gates are independent prerequisites.
If a known fee exceeds its reserve, record the actual obligation, stop and retain
the breach; never clamp the fact to make the inequality pass. Unknown amounts
must not be represented by zero or a conveniently finite proven upper bound.

Initially P and F are zero only for the independently verified clean local
inventory, not for unknown Broker liabilities. Before BUY approval/dispatch,
reserve full principal, entry fees and exit fees together. Keep P at the full
BUY commitment for the round; no second BUY or reuse of unused capacity. For
fees, retain observed charges plus each unresolved reserve. A reserve portion
may be replaced by an observed charge only after reviewed reconciliation proves
the portion has no additional possible charge; otherwise retain both. No rebate,
expected sale proceeds or future fill increases B or replenishes the BUY budget.

| Event | Conservative proposed response |
| --- | --- |
| Partial fill / executable remainder | Keep full original BUY principal and unresolved fees reserved; stop further dispatch pending reconciliation. Never round a partial holding up to one share for SELL. A fractional/uncertain holding is outside this profile; no autonomous completion, liquidation or extra order. |
| BUY resolved | A SELL may be considered only for supported ownership of one whole share, no remaining executable BUY or ambiguous execution, current financial/fee evidence and a separate fresh approval. Non-fill or fractional fill does not authorize a one-share SELL. |
| Unknown/missing commission or orphan fee | Stop new dispatch, retain unresolved reserves and observations; no timeout-to-zero. Resolve exact execId and applicable coverage before reconsidering any order. |
| Corrections / conflicting activity | Preserve originals and corrections, quarantine unsupported semantics, retain all possibly owed principal/shares/fees and stop. No automatic netting, replacement booking or reserve release. |
| SELL / round completion | Reserve the exact owned share; move R_exit once into unresolved SELL fees. Do not credit proceeds to BUY capacity or reset the round. A partial/unfilled SELL does not authorize a second SELL; further action is outside this round and separately reviewed. |
| Crash / restart / uncertain persistence | Start execution-fenced with Kill Switch ON, invalidate all unconsumed approvals and reconstruct conservative commitments from retained pins/journal and Broker evidence. No dispatch until complete supported reconciliation and fresh approval. Unknown history or a broken checkpoint cannot be repaired into permission. |

No reservation is released solely because a socket closed, a DAY order expired
locally, a cancellation was requested or an order status appeared terminal.
Release requires separately reviewed execution/fee finality and durable recovery
rules that do not yet exist for real IBKR execution. Retaining reservations may
leave the round unable to complete; operator supervision is no fill/exit guarantee.

## Mandatory STOP conditions and reviewable assumptions

Every condition below is an **absolute STOP for execution under this proposal**:

- Unknown/conflicting Paper identity, unexpected Live account, account/session
  mismatch, or unverified order permissions, restrictions or required no-borrowing
  facts. No port, prefix, SDK match or operator label substitutes for identity.
- Existing/unexpected external orders or activity, incomplete holdings or order
  ownership, uncertain owner/epoch, copied/restored DB ambiguity or missing pins.
- Unresolved financial evidence required by the selected profile; unknown
  applicable fee coverage; stale, expired, unsupported or conflicting evidence.
- Missing, enabled, conflicting, stale or unverifiable
  `maintainAndResubmitOrdersOnReconnect` evidence, or restart/reconnect/relevant
  configuration change invalidating the previous admission, as specified in H1.
- Order-state uncertainty, duplicate-send risk, partial sends, ambiguous Broker
  responses or uncertain durable approval/send state.
- Missing/conflicting execution or commission evidence, unsupported corrections,
  incomplete BUY resolution or unsupported SELL ownership/quantity.
- Crash/restart pending recovery, broken/incomplete recovery evidence, storage
  failure, Kill Switch activation, expired/reused approval or changed binding.

STOP means no new placement, modification, retry or SELL dispatch, including a
supposed emergency exit. Preserve uncertainty/reservations and investigate.
It cannot undo an order already delivered or guarantee cancellation. Any future
cancellation/containment mechanism needs separate reviewed scope and explicit
authorization; STOP itself is not a Broker request or automatic cancel permit.

Potentially reviewable Paper-only assumptions are honest operator/host control,
one local process/database, no deliberate outside activity, non-atomic observation
within explicitly accepted freshness limits, and acceptance of background risks
outside a narrowly defined local commitment measure (D1-D5). These are assumptions,
not proofs. They require explicit independent review and acceptance before use;
violations stop the round. They cannot waive the absolute STOP list, relabel
unknown liabilities/commissions/external activity as zero or satisfy current
funding gates. If the selected profile still requires evidence that cannot be
obtained, it remains NO-GO rather than silently choosing a weaker profile.

## Existing architecture reuse and the non-atomic send boundary

Reuse the existing components and invariants; no duplicate financial ledger, Risk
Engine, transport layer, reducer or parallel execution core is proposed:

| Existing component | Reuse boundary / present limitation |
| --- | --- |
| [Contract A/B](FINANCIAL_TRUST_CONTRACT.md), [IBKR offline admission](IBKR_EXECUTION_EVIDENCE_ADMISSION_V1.md) | Preserve unchanged. Local exposure arithmetic cannot provide authenticated funding or satisfy their unsupported evidence requirements. |
| [Risk Engine](../src/alphaforge/paper/risk.py) and [core/Kill Switch](../src/alphaforge/paper/core.py) | Reuse projection limits and fail-closed switch behavior through separately approved integration. Pure arithmetic does not authenticate input; the current core is offline/MockBroker only. |
| [Durable execution/idempotency](../src/alphaforge/paper/durable_execution.py), [owner session](OFFLINE_OWNER_SESSION.md), [pinned infrastructure](PINNED_EXECUTION_INFRASTRUCTURE.md) | Reuse durable intent/key binding, fencing and one-use handoff invariants; current fake-only capabilities cannot be relabeled as an IBKR execution path. Real IBKR integration is unimplemented and separately gated. |
| [SQLite journal](../src/alphaforge/paper/storage.py) | Reuse durable ordering, exclusive ownership and pins, without an additional ledger or claims of account-wide exclusivity. Do not treat cooperating file leases as a fence on external clients. |
| [IBKR Native Execution Evidence](IBKR_NATIVE_EXECUTION_EVIDENCE_V1.md) | Reuse execId/fee attribution, retained sources and correction quarantine, not orderStatus-derived fills or fabricated commission finality. |
| [Native Persistence / Replay](IBKR_NATIVE_PERSISTENCE_RECOVERY_V1.md) | Reuse exact-source persistence and replay. The existing journal owns no cash/shares, performs no booking or reservation release and cannot complete real execution recovery. |
| [Scoped Read-Only Acquisition remediation](IBKR_SCOPED_REMEDIATION_V1.md) and [historical candidate](IBKR_SCOPED_READONLY_ACQUISITION_V1.md) | Reuse Collector/Runtime/Wire/Bridge boundaries and provenance. The historical candidate is rejected history; neither document grants new connection permission or supplies missing liabilities/fee/authentication guarantees. |

SQLite commit and IBKR network send cannot form one atomic transaction. Persist
intent/reservations and consumed approval before send; this can leave a committed
local attempt that was never sent. A send can reach IBKR before the local result
is durable. Neither window permits replay/resend by inference. Local idempotency
is not a Broker exactly-once guarantee. Retain the key/attempt and full possible
obligation, fence execution, and use separately authorized read-only reconciliation
to establish actual disposition. Crash-window and lost-response acceptance must
be independently designed and tested before any real execution path exists.

## M1: closed boundary for the first offline implementation PR

The operator reports independent Astra High finding M1 MEDIUM on the same
candidate. The first proposed implementation PR is exactly:
**Offline Supervised Exposure Policy & Approval Binding V1**. The operator reports
**M1 offline implementation design acceptance: GO** from the latest Astra High
entry-gate review and explicitly authorizes local offline M1 coding, synthetic
tests and local commits in the task based on
`45eb6de45b6a4ef7aab38e44f15d9d12c25d0ac6`. This is attributed entry-gate evidence,
not independent recovery of that review's original report. Overall Paper financial
trust-model acceptance remains **PROPOSED / NOT ACCEPTED**; D2/D4 remain unresolved.
Runtime implementation, executable permits, persistent handoff and Paper orders
are **NOT AUTHORIZED**. This narrow authorization does not accept a different
financial profile or relax the Funding Decision ADR or Contract A/B.

Permitted scope is limited to:

- Pure deterministic evaluation of local `P + F + R_exit <= B` claims, with all
  evaluation time, state and evidence supplied explicitly; no clock reads or I/O.
- Versioned bounded policy/input records with closed types, lengths, collection
  sizes, numeric/Decimal bounds, scope and freshness rules. Reuse existing
  Decimal, Risk and contract types; do not create a second Risk engine.
- Exact per-order approval-content binding over every field in the one-shot
  approval proposal, including H1 configuration-evidence claims and their binding.
  Canonical approval-content format v2 binds the approval schema/ID, original
  evaluation time, approved_at and expires_at together with the context/policy;
  content_sha256 itself is excluded. A digest verifies content equality, not
  human approval or authenticated origin.
- Expiry rejection (including equality), mutation/mismatch rejection and reuse
  rejection against explicitly supplied already-consumed intent/key/approval
  state. This is a pure consistency check, not a durable approval consumer,
  global reuse detector or persistent network-handoff authority.
- Conservative UNKNOWN handling: required missing/unverified inputs cannot become
  zero, disabled settings or affirmative admission. Preserve independently known
  blockers; malformed or contradictory inputs reject rather than coerce.
- Explicitly synthetic negative tests and non-authoritative result reports.
  No executable permit, sealed send handle or authority-bearing approval token.

Every result, including the best internally consistent result, must preserve
`execution_authorized = false` and `funding_admitted = false`. No result may be
consumed by a real execution path or converted into an existing permit, financial
admission or READY authorization. Fixture evidence cannot authenticate an account,
configuration setting, fee schedule, owner or human reviewer.

Explicitly excluded: real Broker transport, SDK order sending, `placeOrder` /
`cancelOrder`, configuration acquisition or updates, Live/Paper execution
activation, persistent network-handoff authority, durable approval consumption,
a new financial ledger or execution state machine, modifications to Contract A/B
or `ibkr_paper_simulated_budget_v1`, and weakening of existing Fake-only, Risk,
Kill Switch or idempotency boundaries. No new launcher, Broker integration,
reservation release, actual booking or recovery implementation belongs in this PR.

Offline acceptance requires all of the following:

1. Review a closed file/API scope containing only the evaluator, bounded records,
   content-binding assessment, synthetic tests and directly related documentation.
   Existing execution entry points and authority consumers remain unchanged.
2. Synthetic cases verify exact account/session/contract/side/quantity/price/DAY/RTH,
   fees/budget/Risk, intent/key, owner/epoch, policy/evidence/configuration binding;
   any mutation, version/type/size violation, expired or reused approval rejects.
3. Synthetic boundary cases cover Decimal rounding, budget equality/excess,
   unsupported amounts, partial/unresolved commitments, missing fees, stale or
   conflicting evidence and H1 setting absent/true/unverifiable/wrong-session.
   Restart/reconnect/configuration-change claims invalidate old bindings.
4. Tests exercise the actual evaluator and meaningful negative cases, verify both
   false authorization fields on every outcome and trap network/SDK/clock/I/O
   seams. Repeated pure evaluation cannot mint authority or mutate consumed state.
   Passing these tests proves only offline contract behavior.
5. Required repository checks and independent code audit pass on the exact offline
   commit; scope review confirms no Fake-only/security boundary was weakened.
   Passing code audit does not accept D2/D4 or permit runtime activation.

D2/D4 financial-evidence decisions, actual TWS configuration verification,
applicable fees, account ownership and genuine execution/recovery remain separate
future gates. The offline PR can model unsupported claims as UNKNOWN and test
rejection without obtaining private/runtime evidence or pretending those gates
are closed. It implements neither the full supervised round nor a trading permit.

## Review, implementation and execution gates

The overall financial/runtime/release gates below remain outstanding. M1 offline
design acceptance and this task's local coding authorization are scoped as above;
they do not imply acceptance of the overall trust model or executable integration:

1. Independent **Astra High acceptance** of this proposed trust-model change,
   including each D1-D5 difference, obtainable selected-profile evidence, complete
   applicable order-fee coverage and explicit limitations. Operator-provided
   CONDITIONAL findings are not acceptance of this ADR.
2. Explicit operator authorization for **Offline Supervised Exposure Policy &
   Approval Binding V1**, strictly within M1's closed scope and acceptance criteria,
   after M1 offline design acceptance and any required phase approval. Local
   offline M1 coding is authorized for the task identified above; push, PR delivery,
   Phase 2, persistent authority and real trading integration are not authorized
   by that grant and require separate later decisions and authorization.
3. Offline synthetic negative/crash testing and independent code audit: approval
   replay/expiry/mutation, risk/kill races, clone/owner conflicts, partial sends,
   lost acknowledgments, duplicate attempts, partial fills, fee orphans/corrections,
   budget breaches and broken recovery; no network call counts as a unit test.
4. Verified current Paper session, H1 current-instance disabled-resubmission
   configuration evidence, account identity, permissions/configuration,
   contract/quote/session, ownership and selected-profile financial/fee evidence,
   acquired only under separate explicit read-only authorization. Required facts
   must be independently established; an attestation is not a default substitute.
5. Separate authorization before **any real Paper order**, with exact per-order
   approval and all runtime gates passing. No funding consistency result or
   design/code review is an execution permit. No auto-retry or automatic rearming.
6. End-to-end supervised BUY/SELL, accounting, persistence/reconciliation/recovery
   acceptance under separately authorized bounded attempts. Every individual order
   requires gate 5 first; end-to-end results are not claimed before the first
   authorized attempt and are required before release acceptance.

External blockers include original-review provenance, an accepted distinct
financial profile (if proposed), current identity/permissions, liability scope,
applicable entry/exit fee coverage, remote ownership/availability, genuine runtime
compatibility and complete execution/fee/recovery integration. Neither a numeric
budget nor a clean order snapshot resolves these blockers. If independent review
cannot justify the narrower profile, retain the existing NO-GO rather than
implement a workaround.

Ready only for independent Astra High **design review**, with the open questions
above explicit. M1 offline entry-gate GO does not establish overall financial
acceptance, runtime implementation readiness or runtime verification. The local
M1 implementation requires independent code audit. Paper Execution and Live
Trading remain **NO-GO**.
