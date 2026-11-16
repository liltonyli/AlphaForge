# IBKR Financial Evidence & Admission Gate V1: offline coverage diagnostics

Status: local Phase 1 implementation; independent Astra High audit pending.
**Funding Admission: NO-GO. Paper Execution: NO-GO. Live Trading: NO-GO.**

Base: `40f40ee6aa9ba9a33dbd54666f5b08d19cfab0a0`.
The connected GitHub API confirmed latest main equals this Base and its
push-triggered [post-merge CI #115](https://github.com/liltonyli/AlphaForge/actions/runs/43802223556)
completed successfully before development. Work is isolated on
`feature/ibkr-financial-evidence-gate-v1` in
`/private/tmp/alphaforge-ibkr-financial-evidence-gate-v1`.
No push, PR, merge, Broker operation or paid service is authorized by this module.

## Pre-implementation architecture assessment and scope decision

Inspected the actual Base versions of the Funding Decision ADR, Supervised
Exposure ADR, Financial Trust Contract, Execution Evidence Admission V1, and
`execution_admission.py`, `execution_evidence.py`, `supervised_exposure.py`,
`paper_readiness.py`, financial evidence/validation types and Risk projection.
Their findings permit a useful **offline coverage-consistency module** without
changing financial semantics. They do not permit a positive funding gate.

Existing evidence classes and their limits:

| Class | Already established at this Base | Limit / consequence |
| --- | --- | --- |
| A: independently verifiable existing evidence | Repository schemas, exact validators, fee category membership, content equality, deterministic arithmetic, false authority properties, and the identified successful main CI run can be inspected independently. | These establish software behavior and traceability only. No current account liability or fee fact has been independently established by this task. |
| B: operator-attested assumptions | Intended Paper environment, single operator, no deliberate other-client activity, selected budget, intended fee plan and accepted non-atomic collection may be recorded as attributed assertions. | They cannot replace Broker facts, authenticate identity or establish exhaustive liabilities or a fee upper bound. |
| C: Broker observations requiring separate acquisition authorization | Current account restrictions/borrowing facts, native contract, account-specific Paper fee plan/route/charge terms, statements and amendments, transfers/adjustments, all-client orders, executions and commissions. | Existing source labels and SDK observations are not authentication. Collection and an independently accepted verification method are separate work. Nothing here authorizes them. |
| D: unknown or externally unverified obligations | Unpublished liabilities, omissions, future outside activity, delayed fees, corrections and finality, all possible execution/charge paths. | Missing or unavailable sources cannot imply zero; no authoritative exhaustive current source or guaranteed future fee bound is established. |
| E: new formal decision required | A narrower local-commitment objective accepting unquantified background obligations; finite planning reserves in place of guaranteed all-fill fee bounds; a newly accepted financial profile or positive admission authority. | **PROPOSED / NOT ACCEPTED.** Separate explicit authorization and independent design acceptance are necessary. This implementation does not select such a profile. |

This assessment relies on repository contracts and their recorded limitations.
It does not repeat the external feasibility audit, recover the missing original
Astra review, fetch a public pricing table, certify a current IBKR publication
policy, or assert any actual rate/account observation.

## D2/D4 decision matrix

| Requirement | Existing evidence / classification | What this implementation validates | Still unverified; necessary external evidence | Paper V1.0 consequence |
| --- | --- | --- | --- | --- |
| D2 source identity/provenance and binding | A: typed Binding/Provenance and source hashes; B/C: supplied attribution | Exact source ID/reference, original metadata equality, schema, SDK and full account/session/client/owner/lease/database/policy binding; duplicate or conflicting sources deny | Authenticated custody and source/account identity require an independently accepted acquisition/verifier, not hashes | No identity/funding admission |
| D2 interval, publication and corrections | A: original acquisition and coverage timestamps; C: reported source scope | Requested interval containment; original coverage equality; publication/correction cutoffs, expiry, age and collection duration; no timestamp refresh | Authoritative current publication coverage and correction limitations; a historical statement cannot certify the later interval | Historical/snapshot-only support is explicitly unsupported for exhaustive liability coverage |
| D2 known obligations | Existing LiabilityCoverage has five gross categories | Missing amounts remain unknown; nonzero transfers, adjustments, orders, existing fees or other liabilities block through the existing evaluator; zero claims receive a separate observation diagnostic | Actual current gross amounts, unresolved obligations and complete account scope need authenticated sources | Net cash, matching account summaries and empty orders cannot close D2 |
| D2 unpublished/unresolved obligations | B: absence assertions; D: unreported liabilities | Explicit unknown/nonzero/unresolved diagnostics; known nonzero facts block even with other gaps | An authoritative exhaustive current source with explicit unreported/correction coverage is not established | D2 independent completeness remains INDETERMINATE |
| D2 outside activity | B: intended exclusivity; C: scoped order observations; D: future activity | Existing all-client-order requirements plus absence/unknown declarations and later external-activity timestamps; contradictory absence is INVALID | Separately authorized current cross-client observations and accepted continuity/ownership model; snapshots cannot fence future clients | Outside activity blocks; no exclusivity certificate |
| D4 selected Paper plan and applicability | C: required account-specific facts; public rates are references | Explicit FIXED/TIERED/UNKNOWN, selected/observed equality, exact contract/SMART route, candidate side and account applicability; existing candidate/policy digest | Authenticated account-specific Paper applicability and terms, effective plan, route and charging conditions | UNKNOWN/ambiguous/wrong plan cannot pass declared applicability; no Fixed/Tiered default |
| D4 categories and charge rules | A: six existing FeeCategory values and total-candidate bounds | Every category and explicit per-order/per-fill, minimum, rounding, possible-execution and correction coverage declaration; missing/delayed and additional-category uncertainty | Complete actual applicable charges, minima/rounding, partial execution paths and amendments, including obligations represented by OTHER | Missing categories/rules remain incomplete; no Alpaca pricing assumptions |
| D4 total candidate bound | Existing IBKR bound claims and exact upward-cent summation | Existing all-fill coverage, fee budget/context checks; additional necessary minimum-charge floor for the declared possible execution count | Independently justified total bound for all possible fills and corrections; a finite supplied number or buffer cannot prove this | D4 independent applicability/bound remains INDETERMINATE; no new finite upper bound is produced |
| D4 fee finality | D: late fees/corrections unresolved | Honest non-finality retained; claiming finality is UNSUPPORTED_REQUIREMENT and blocks; new corrections require reevaluation | Independently accepted finality/coverage evidence and recovery rules | No booking, settlement, reservation release or final-fee certification |
| Alternate D2/D4 trust model | E: supervised-exposure proposal only | No alternative is selected or evaluated as an accepted financial profile | Separate formal decision, operator authorization and independent acceptance of each changed obligation | **PROPOSED / NOT ACCEPTED**; per-order approval cannot waive the current NO-GO |

## API and reuse

`ibkr.financial_coverage.assess_financial_coverage(candidate, evidence, policy,
inputs, context)` is pure and deterministic. Every input and clock is explicit.
It takes the existing Candidate, ExecutionEvidence and SimulatedBudgetPolicy;
it recomputes `assess_execution_admission` rather than accepting a saved report.
There is no CLI, importer, collector, source-file reader, clock read, SDK call,
permit, executable handle, state mutation or persistent financial booking.

The new records supplement the existing contracts:

- `SourceDescription` retains the original Provenance, declared source form,
  coverage interval, publication time, correction cutoff and limitations. It
  must match the underlying liability/fee node's entire provenance exactly.
  Missing publication/correction facts remain unknown. Historical reports,
  snapshots and public rates are explicitly distinguishable from a hypothetical
  current liability-coverage source or account-specific fee terms.
- `LiabilityDetails` adds publication/correction completeness, unpublished and
  unresolved obligations, outside-activity uncertainty and the last known event.
  Existing LiabilityCoverage supplies all five gross liability amounts and its
  own original coverage interval; it is neither copied into a new ledger nor netted.
- `FeeDetails` supplies the selected/observed plan, contract, route, supported
  sides, account applicability, additional-category coverage, delayed/missing
  evidence and explicit non-finality. A BUY assessment does not certify a future
  SELL. Reevaluate a separately bound SELL candidate and evidence at its own time.
- `FeeTerms` covers each existing COMMISSION, SEC, TAF, CAT, ROUTING and OTHER
  category. Rule descriptions are retained as attributed text, not parsed pricing.
  A bound-support flag is only a declaration. Unknown/unmodeled rules stay unknown.
- `CoverageContext` declares the requested interval and current/prior UTC and
  monotonic samples. Missing watermarks cannot establish clock consistency;
  rollback or unequal elapsed durations blocks. V1 requires exact agreement at
  microsecond UTC resolution; it does not infer tolerance or read a clock.

The source descriptions represent the scope of supplied observations, not the
future effective period of a fee schedule. Liability publication cannot precede
its reported period end. Fee terms can have been published before their current
applicability observation. No source coverage may extend past its original
acquisition completion. Requested coverage is never silently shortened.

At most 32 records are accepted per input tuple; ordinary strings are nonempty
printable ASCII up to 512 characters. Existing Binding/Provenance restrictions,
UTC, version 1, exact runtime types, bounded integers/Decimals and original
constructors are rechecked via the existing validator. The source registry
requires distinct IDs and references, exact references from the two detail
nodes, and rejects extra, duplicate or contradictory records rather than merging
them. Two records naming the same source cannot become independent corroboration.

A source hash is checked for shape/equality only. Raw source bytes, source parsing,
actual custody, semantic correctness of rule prose, true publication completeness,
watermark authenticity and coherent relabeling of fabricated data are **not
verified**. No accepted independent financial verifier exists in V1. Explicit
`claims_authenticated=true` is rejected, including on synthetic evidence; removing
that flag cannot create proof. This limitation is part of the result contract.

## Fee arithmetic boundary

All existing total-bound arithmetic stays in `execution_admission.py`, including
per-category upward cent rounding and comparison with the full candidate fee
budget. No modeled total or maximum future charge is invented or exported here.

The supplementary necessary consistency check uses explicitly supplied, disjoint,
already-rounded cent minimum charges:

```text
possible-charge floor = per_order_minimum + max_executions * per_fill_minimum
supplied category upper_bound >= possible-charge floor
```

`max_executions` is a claimed possible execution count, never inferred from shares
or assumed to be one. It requires a separate all-possible-executions declaration.
For overlapping minima, other rounding conventions or unmodeled charge rules,
inputs must leave support unknown/false; no fee formula is inferred from prose.
The floor is not an upper-bound derivation, an actual IBKR rate rule, or proof that
an execution count is exhaustive. Sub-cent minima are rejected to avoid silently
skipping per-charge rounding. Existing isolated Decimal arithmetic and amount
bounds are reused; caller Decimal precision/traps cannot change results.

For example, two fictional fills with a supplied USD 0.06 per-fill minimum
contradict a supplied USD 0.10 total category bound. USD 0.12 would satisfy only
this necessary arithmetic comparison, not prove total fee coverage or finality.
An arbitrary larger buffer remains unauthenticated and cannot close D4.

## Reports and preserved trust boundary

Five dimensions use the existing AdmissionOutcome enum, with precedence
INVALID > BLOCKED > INDETERMINATE > CONSISTENT_UNVERIFIED:

1. Existing contract: aggregate recomputed IBKR consistency, including its Risk checks.
2. D2 declared scope: internal consistency of supplied liability coverage declarations.
3. D4 declared scope: internal consistency of supplied fee applicability/coverage declarations.
4. D2 independent completeness: always INDETERMINATE / UNSUPPORTED_REQUIREMENT.
5. D4 independent applicability and bound: always INDETERMINATE / UNSUPPORTED_REQUIREMENT.

Thus the aggregate result is **never CONSISTENT_UNVERIFIED or an admission**;
it is at best INDETERMINATE. Scoped consistency does not override failures in
other dimensions. `COVERAGE_COMPLETE_WITHIN_DECLARED_SCOPE` means all declared
checks completed, not independently established coverage. `OBSERVED_ZERO_WITHIN_DECLARED_SCOPE`
records only the five supplied gross zero observations and may coexist with
incomplete, unsupported, unknown or conflicting evidence. Unknown future and
unpublished obligations are not collapsed into that zero diagnostic.

Other diagnostics include COVERAGE_INCOMPLETE, APPLICABILITY_UNVERIFIED,
SOURCE_STALE, CONFLICTING_EVIDENCE, UNSUPPORTED_REQUIREMENT, MISSING_EVIDENCE,
UNKNOWN_OBLIGATIONS and KNOWN_OUTSTANDING_OBLIGATION. The public report retains
all distinct diagnostics, including fee categories, rather than hiding gaps
behind a single success marker. Duplicate report findings are invalid. Empty or
partial reports do not manufacture completion; a zero-only finding or digest
cannot produce scoped consistency. Exact report schema is revalidated on reads.
A fabricated explicit completion finding is still only an unverified data claim.

Every result permanently exposes authenticated, identity_admitted,
funding_admitted, execution_authorized and trading_authorized as false. Boolean
coercion raises. Redacted JSON includes only fixed vocabulary and these flags;
no account IDs, references, source hashes, rule text, amounts or exception content.
The private input digest binds the entire supplied graph, not authenticity or
currentness. Reevaluate all original/current inputs when anything changes. No
report consumer or execution integration exists.

Contract A, Contract B, `ibkr_paper_simulated_budget_v1`, Funding Decision ADR,
Supervised Exposure **PROPOSED / NOT ACCEPTED** status, Risk, Kill Switch, order
idempotency, durable execution/recovery and acquisition code are unchanged.
Research capital USD 2,000 and development ceiling USD 300 remain separate;
authorized spending is zero. No Phase 2 approval is inferred.

## M3-01 targeted diagnostic-completeness remediation

Rejected audit candidate: `d168eeb7745a7bc4aa612a6a8924a9338217b226`.
Its history is retained. The operator reported independent MEDIUM finding
M3-01; the original retained audit file was located and run unchanged before
and after this correction. This is remediation, not independent re-audit acceptance.

The rejected implementation nested all LiabilityDetails/FeeDetails checks under
the presence of their foundational LiabilityCoverage/FeeCoverage node. A missing
foundation therefore hid independently checkable supplementary blockers behind
MISSING / INDETERMINATE. The eight original failures were reproduced:

| Missing foundation plus original fictional mutation | Before: affected dimension / aggregate | After: affected dimension / aggregate | Additional retained finding |
| --- | --- | --- | --- |
| D2 unpublished_obligations = 0.01 | INDETERMINATE | BLOCKED | KNOWN_OUTSTANDING_OBLIGATION |
| D2 unresolved_obligations = true | INDETERMINATE | BLOCKED | KNOWN_OUTSTANDING_OBLIGATION |
| D2 external_activity_absent = false | INDETERMINATE | BLOCKED | KNOWN_OUTSTANDING_OBLIGATION |
| D2 last_external_activity_at = evaluation time, absence = false | INDETERMINATE | BLOCKED | KNOWN_OUTSTANDING_OBLIGATION |
| D4 missing_or_delayed = true | INDETERMINATE | BLOCKED | COVERAGE_INCOMPLETE with BLOCKED severity |
| D4 selected FIXED, observed TIERED | INDETERMINATE | BLOCKED | CONFLICTING_EVIDENCE |
| D4 route = WRONG | INDETERMINATE | BLOCKED | CONFLICTING_EVIDENCE |
| D4 finality_established = true | INDETERMINATE | BLOCKED | UNSUPPORTED_REQUIREMENT with BLOCKED severity |

MISSING / INDETERMINATE remains present in every after-result; no foundation is
fabricated. The original fourth D2 counterexample supplies a known activity time
with absence=false. A separate new test supplies absence=true with that same
activity time and requires INVALID / CONFLICTING_EVIDENCE, retaining the known
exposure and missing-foundation findings as well.

D2 and D4 now check available supplementary records independently of foundation
presence, after the existing exact graph validation. Referenced source metadata
still receives its own binding, SDK 1052.1 scope, time/freshness, publication,
correction, source-role and authenticity-claim checks when the foundation is
missing. Existing SDK scope validation is also applied at that source-local
boundary because the absent foundation can no longer supply it. Missing or
unsupported source material is still diagnosed; a blocking supplied claim is
never authenticated by this process.

Only operations requiring both inputs are conditional: provenance equality,
liability coverage-interval equality, observed gross-zero extraction and the
comparison of a declared fee minimum floor with an actual supplied total bound.
Absent foundation leaves these comparisons unverified; it is not a matching
source, a zero liability or a zero/finite fee bound. Available term-level
validation remains active without a total bound.

Finding accumulation, report serialization, completion rules and precedence
**INVALID > BLOCKED > INDETERMINATE > CONSISTENT_UNVERIFIED** are unchanged.
Missing foundation cannot erase a separately evaluated blocker or produce
complete coverage. Malformed graphs still fail closed with INVALID; this change
does not add partial parsing of invalid graphs or claim exhaustive diagnostics
after a structural validation failure. All five authority properties remain
false, and both independent proof dimensions remain INDETERMINATE.

The original 126 focused tests remain byte-identical. A new focused file retains
the original two audit counterexample functions and helper with identical ASTs
(16 cases including their present-foundation controls), plus 64 targeted cases.
See PROGRESS for exact runs, retained before/after diagnostics, hashes and the
pending independent Astra High targeted re-audit.

## Verification and audit handoff

See the Module 3 entry in [PROGRESS](PROGRESS.md) for actual final commands/counts,
OS denial checks, versions, lock hash and local verification artifacts. Tests use
fictional claims only and explicitly assert false authority on every assessed
case. The dedicated suite covers every requested adversarial class, source/clock
and report-contract boundaries, deterministic recomputation, no I/O/clock reads,
Decimal context isolation and changed-input fingerprints.

Independent Astra High audit is pending. This module is reviewable as an offline
diagnostic artifact only; it does not recover or claim acceptance of prior audit
reports. Remaining external blockers include authentic current Paper identity,
exhaustive liability/publication/correction coverage, other-client continuity,
actual plan/applicability and all-fill fee bounds, and genuine execution/recovery.
Any proposal to accept weaker D2/D4 requirements, substitute reserves for bounds,
or introduce a positive funding authority requires a new formal decision and
independent acceptance. Those parts are deliberately unimplemented.
