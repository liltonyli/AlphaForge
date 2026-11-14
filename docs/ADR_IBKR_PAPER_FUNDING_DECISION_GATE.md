# ADR: IBKR Paper Funding Evidence Decision Gate

- Recorded: 2026-11-13.
- Status: decision recorded for documentation review; no implementation or trading approval.
- Repository: `liltonyli/AlphaForge`.
- Base: `df029263c249f0d26d4ee03ebbde929857581117`.
- Scope: Phase 1 documentation only; US equities/ETFs in the existing universe
  (SPY, QQQ, NVDA, AMD, MSFT).

## Context and evidence attribution

This ADR records the completed independent IBKR Paper Funding Evidence Decision
Gate as reported by the operator in the task brief [D1]. It does not repeat the
feasibility investigation, perform a new independent financial audit, or attest
to any actual account state. Four evidence classes remain separate:

| Class | Basis and limit |
| --- | --- |
| Source-backed findings | Official IBKR references [S1-S6] describe reporting, account tags, orders, executions and pricing. General documentation does not authenticate this account or certify current completeness. |
| Existing implementation facts | Repository contracts and code at Base [R1-R5] provide offline claim consistency and evidence retention, without positive identity, funding or execution admission. |
| Operator-transcribed prior audit verdicts | The six verdicts below are supplied in [D1]. The full latest decision report was not supplied or located in tracked repository documentation; its exact artifact, author, date, reviewed revision and underlying evidence cannot be independently verified here. |
| Unresolved assumptions | Actual Paper identity/permissions, exhaustive liabilities, fee applicability/bounds, external activity and real recovery remain unproved. Neither source labels nor consistent arithmetic close these gaps. |

[D1] is the operator's transcription of the final report from a separate
**Astra High Codex Thread**, supplied in the 2026-11-13 task brief and follow-up.
The operator confirms that no complete report file path or GitHub link is
currently verified. The verdicts are **Operator-transcribed prior audit verdicts**;
this task has not independently read or verified the original Astra High report.
No original report URL, file path, hash or reviewer identity is invented.
Independent verification of its exact wording, reviewed revision, evidence and
approval scope is **INDETERMINATE** because the original report is unavailable.
Any conclusion requiring those missing details is likewise INDETERMINATE;
operator transcription alone cannot establish them. Recovering report provenance
remains a documentation-review follow-up, not a reason to relax a gate.

The earlier **Astra High financial audit** original report is **not independently
recoverable** from the material available to this task. Its location, exact
wording, reviewed revision and approval scope are not established. Historical
repository mentions of independent audits do not recover that report or establish
acceptance of this ADR, the IBKR admission contract or a future trading design.

## Operator-transcribed prior audit verdicts

The following preserves the operator's transcription [D1]. These are prior audit
verdicts as reported by the operator, not independently verified conclusions of
this documentation task:

| Question | Reported verdict |
| --- | --- |
| Paper identity feasibility | **CONDITIONAL** |
| Liability completeness | **NOT ESTABLISHED** |
| Fee upper-bound feasibility | **NO-GO** |
| Paper-only simulated funding contract | **NOT DEFENSIBLE for positive execution admission** |
| Paper Execution | **NO-GO** |
| Live Trading | **NO-GO** |

CONDITIONAL identity feasibility is not current authenticated identity or
permission. The negative funding verdict concerns the present evidence and
contracts; it does not claim a universal impossibility theorem about every
future Paper-only design.

## Limitations and consequences

### 1. Paper Activity Statements and publication cutoffs

IBKR documents daily Paper account statements [S1]. Availability of a historical
statement does not establish complete liabilities at a later admission instant.
Statement period end, publication time, acquisition time and decision time must
remain distinct. No guaranteed Paper-specific publication deadline, exhaustive
intraday coverage or correction-finality cutoff for this account has been
established by the supplied decision summary. A later download cannot extend a
statement's coverage into the unreported interval. Required sections, account
scope, original publication and subsequent corrections would need explicit
provenance. A missing or unpublished statement/entry cannot be interpreted as
zero liabilities. This is the decision's evidentiary limitation, not a claim
that IBKR guarantees no such source could ever exist [D1, R2].

### 2. Unpublished liabilities and external orders

An empty order snapshot, positions list or local reservation inventory cannot
certify the absence of unpublished fees, transfers, adjustments, obligations or
activity from other clients. IBKR distinguishes client-scoped and all-order
queries, and an all-open-orders request does not provide continuing synchronization
of other clients' activity [S3]. Query completion is not an account-wide liability
certificate or a fence against another operator. No authoritative exhaustive,
current gross-liability source has been established [D1, R2]. Known external
orders, unknown external-order coverage and unresolved activity must block any
future authorization; net cash must not conceal gross obligations.

### 3. Account cash, buying power and borrowing semantics

IBKR defines separate cash, settlement, valuation and purchasing-capacity tags;
account summary changes are published on a three-minute cycle [S2].
`TotalCashValue`, `SettledCash`, `BuyingPower` and `NetLiquidation` are not
interchangeable. A tag or their numerical agreement does not prove borrowing is
disabled, all obligations are accounted for, or funds meet Contract A. The
existing IBKR cap uses the minimum of explicit simulated budget, observed USD
cash and buying power only after its other claim checks; this conservative
arithmetic does not authenticate any input [R2]. No leverage, borrowed cash,
rebates or inferred future sale proceeds may create capacity.

### 4. Fixed/Tiered applicability and complete fee upper bounds

IBKR publishes distinct Fixed and Tiered pricing with conditions and third-party
fee treatment [S4]. A public rate table does not establish the actual Paper
account's applicable plan, routing, entity, charge treatment or future effective
schedule. A commission estimate or one observed fee is not a complete bound.
The reported fee feasibility is NO-GO [D1]: no defensible applicable total bound
has been established across all possible partial fills, minima, routing,
regulatory/clearing charges and corrections. Do not assume Fixed includes every
charge, select the cheaper plan, apply Live pricing to Paper without evidence,
or declare missing fees zero. R2 requires explicit COMMISSION, SEC, TAF, CAT,
ROUTING and OTHER bounds and applicability explanations, including every partial
fill; an arbitrary buffer cannot substitute for that evidence.

### 5. Execution corrections, partial fills and unresolved activity

IBKR distinguishes executions, commissions and partial fills; its legacy API
reference also describes correction execution identifiers and client visibility
limits [S5]. It is a deprecated reference, not current runtime acceptance.
Neither an order status nor an execution end marker proves financial finality,
complete history or absence of late fees/corrections. At Base, native evidence
links fees by execId, preserves missing/orphan fees as incomplete, and quarantines
unsupported correction families [R3]. Persistence replays evidence but does not
book fills, release reservations, settle fees or complete real execution recovery
[R4]. Partial fills and uncertain sends retain conservative obligations; elapsed
time or a terminal-looking status cannot release them. Actual correction,
reconciliation and restart completeness remain unresolved [D1].

### 6. Current Paper identity and permission authentication

A Paper label, port 7497, DU/DUR prefix, SDK handshake, `managedAccounts` match,
operator attestation or content hash alone does not authenticate the current
Paper environment, account or execution permission [R2, R5]. Official
configuration readback describes settings [S6]; it does not turn this task into
an authorized acquisition or prove the current runtime. Read-Only evidence is
not permission to trade. Current authenticated identity, account ownership,
restrictions, permissions and authorization/revocation authority remain
unestablished. Identity feasibility is CONDITIONAL; current identity admission
stays false. No credential, private evidence or Broker inspection is authorized
by this ADR.

## Architecture decision

Preserve Contract A and Contract B unchanged [R1]:

- A: `settled_unlevered_available_cash`, with basis
  `independent_settlement_record` and its existing strict evidence requirements.
- B: `paper_simulated_spending_cap_v1`, an offline Alpaca hypothetical spending
  assessment, without funding/readiness conversion or execution integration.

Preserve the current IBKR `ibkr_paper_simulated_budget_v1` offline admission
contract unchanged [R2]. Its best outcome is `CONSISTENT_UNVERIFIED`.
`authenticated`, `identity_admitted`, `funding_admitted`,
`execution_authorized` and `trading_authorized` remain permanently false.
No positive funding permit is created. No execution authorization flag, risk
limit, Kill Switch, reservation, recovery requirement or execution path changes.
Evidence persistence and successful synthetic tests cannot upgrade these reports.

The earlier isolated Paper-budget ADR [R6] concerns an Alpaca candidate and its
approval stages. Its operator-reported design review is not IBKR funding
acceptance, Phase 2 approval or trading authorization. This ADR preserves those
boundaries and grants no implementation approval, spending or phase advancement.
The USD 2,000 research capital and USD 300 development ceiling over 12 weeks
remain separate; authorized spending remains zero.

## Alternative: future separately approved Paper-only bounded-risk architecture

A possible future proposal could define an isolated Paper-only bounded-risk
contract. It is **NOT approved for trading**, accepted implementation or a
positive funding permit. It requires separate explicit proposal authorization,
independent design review and applicable phase/implementation approvals. It
cannot silently weaken, reinterpret or bypass A, B or the current IBKR contract.
Any different evidence standard must be named, justified and reviewed explicitly;
accepting an assumption must never be presented as proving exhaustive liabilities.

## Product scope: V1.0 and optional future enhancement

The operator's revised scope supersedes the earlier continuous-automation goal
for V1.0. AlphaForge remains single-user, single-Mac, IBKR Paper-only, with a
restricted strategy set. The roadmap is:

- **V1.0:** Strategy signal → Risk assessment → Prepared order → Explicit
  per-order operator approval → IBKR Paper execution → Fills/fees →
  Persistence/reconciliation/recovery.
- **Optional Future Enhancement — version TBD:** Bounded, pre-authorized
  automated Paper execution is only an upgrade possibility, subject to separate
  design and safety acceptance. Advance risk limits, authorization expiry,
  Kill Switch, idempotency and anomaly shutdown require explicit review.
- **Live Trading:** Separately gated and **NO-GO**; this roadmap grants no
  Live authority.

There is no commitment to deliver automated trading in any specific release.
Its version, schedule and scope remain undecided. V1.0 must not depend on
developing unattended trading capabilities.

V1.0 requires explicit human approval for each prepared order. Unattended order
scheduling, long-lived automatic execution permits, automatic rearming and
autonomous order resubmission are outside V1.0 scope and must not be implemented
as part of it. Unknown responses must be isolated and reconciled, without
assuming approval authorizes another submission.

Per-order approval is necessary but not sufficient: it does not substitute for
missing financial evidence or convert `CONSISTENT_UNVERIFIED` into execution
permission. Paper account identity, funding evidence, Kill Switch, durable
idempotency, uncertain-response isolation, persistence, reconciliation and
recovery remain required. All existing STOP conditions and contracts remain in
force. This scope clarification authorizes no implementation or trading;
Paper Execution and Live Trading remain **NO-GO**.

## Requirements for a future bounded-risk proposal

Before consideration, that proposal must define:

1. An evidence/assumption register separating proven Paper-only facts from
   explicitly assumed facts, with provenance, applicability, freshness, expiry
   and failure consequences. No assumed environment, liability or fee fact may
   be relabeled as authenticated evidence.
2. Strict numerical maximum simulated exposure, including aggregate outstanding
   and uncertain commitments, full fees, per-order/account limits and time
   horizon. No numeric limit is selected or approved by this ADR.
3. Exactly one operator on one Mac, one authenticated Paper account and one
   execution process, with reviewed ownership/pin lifecycle and detection/response
   for other clients, manual orders, clones, restarts and ownership uncertainty.
4. Conservative unresolved-order reservations covering full possible execution
   and fee obligations until independently reconciled. Partial fills, timeouts,
   unknown send responses and cancel requests do not free capacity by themselves.
5. No leverage, shorting, borrowing or inferred future sale proceeds. Supported
   SELL ownership and fees must be established without anticipating proceeds.
6. Known external-order and fee uncertainties, explicit treatment of each, and
   independently justified applicable complete bounds. Unknown liabilities,
   unresolved external orders or unbounded applicable fees remain STOP conditions;
   a small simulated budget is not evidence that these gaps are closed.
7. Kill Switch behavior, checks at the actual send boundary, and fail-closed
   handling of unknown responses, stale evidence, corrections, conflicting
   ownership and incomplete recovery. Preserve reservations during uncertainty;
   no automatic retry or Live fallback may infer permission.
8. Separate operator consent and execution authorization. V1.0 must bind explicit
   per-order human approval to the exact prepared order, account, intent, caps and
   session, with current evidence and authorization checks at execution. Only a
   separately designed and safety-accepted optional future enhancement may use
   bounded pre-authorization scoped to restricted strategies, allowed intents,
   risk caps, expiry and
   revocation. Every automated order would still require runtime gates; expiry,
   revocation or an envelope violation must stop execution. Design approval,
   a financial assessment or consent to read data is not execution authorization.
9. Evidence required before any real Paper order: recovered decision-report
   traceability; independent acceptance of the exact proposed contract and
   implementation; authenticated current Paper identity/permissions; current
   liability/external-order and all-fill fee coverage; reviewed ownership,
   quotations/session/restrictions and reservation state; completed reconciliation
   and restart recovery; actual runtime compatibility evidence acquired under
   separate authorization; negative/crash/unknown-response verification; and
   explicit per-order operator approval plus separate execution authorization for
   V1.0. Any optional future pre-authorization requires separate design and safety
   acceptance; this ADR does not replace current per-attempt requirements with
   standing authorization.

Whether to commission such a proposal, which assumptions could be acceptable,
what maximum exposure and authorization term to allow, and how to obtain missing
authoritative sources and real recovery evidence remain unresolved decisions.
No implementation work or real order is authorized to answer them by this
documentation task.

## Mandatory STOP conditions

Unknown Paper identity, incomplete liabilities, unbounded applicable fees,
unresolved external orders, stale evidence, uncertain ownership or incomplete
recovery **must not result in execution authorization**. Retain conservative
reservations, fail closed and require investigation and fresh independently
reviewed evidence; do not infer a zero, refresh an old observation's timestamp,
auto-clear the Kill Switch or promote a consistency report into a permit.

Paper Execution and Live Trading remain **NO-GO**. Documentation review readiness
means only that this record can be reviewed; it is not financial, implementation,
release or execution readiness.

## References and traceability

Official public references were checked only for citation support on 2026-11-13;
this was not a repeated feasibility study or account-state validation. No exact
fee rate or statement publication deadline is asserted here.

- S1: [IBKR Broker Portal for a Paper Trading Account](https://www.ibkrguides.com/brokerportal/papertradingaccountportal.htm)
  — Paper daily statements; not an intraday completeness guarantee.
- S2: [IBKR Account Summary](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary)
  — distinct account tags and update cadence; already referenced by the Collector.
- S3: [IBKR Open Orders](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/open-orders)
  — query/client scope and synchronization limitations.
- S4: [IBKR Stock Commissions](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php)
  — published pricing structures and qualifications, not account applicability.
- S5: [IBKR Executions and Commissions (deprecated API reference)](https://interactivebrokers.github.io/tws-api/executions_commissions.html)
  — partial fills, commissions and corrections; does not establish current SDK/runtime acceptance.
- S6: [IBKR Setting Management](https://www.interactivebrokers.com/docs/tws-api/doc/setting-management)
  — configuration readback reference already used by handshake/wire documentation.
- R1: [Financial trust contracts](FINANCIAL_TRUST_CONTRACT.md).
- R2: [IBKR offline execution evidence/admission](IBKR_EXECUTION_EVIDENCE_ADMISSION_V1.md)
  and [pure assessment implementation](../src/alphaforge/ibkr/execution_admission.py).
- R3: [IBKR native execution evidence](IBKR_NATIVE_EXECUTION_EVIDENCE_V1.md).
- R4: [IBKR native persistence and recovery](IBKR_NATIVE_PERSISTENCE_RECOVERY_V1.md).
- R5: [IBKR handshake activation gate](IBKR_HANDSHAKE_ACTIVATION_GATE_V1.md).
- R6: [Existing isolated Paper execution budget ADR](ADR_PAPER_EXECUTION_BUDGET_V1.md).
- D1: **Operator-transcribed prior audit verdicts** from the separate Astra High
  Codex Thread, identified above; full original report unavailable and original
  report-dependent verification **INDETERMINATE**. Earlier Astra High financial
  audit original: **not independently recoverable**. Neither is assigned an
  invented repository location.
