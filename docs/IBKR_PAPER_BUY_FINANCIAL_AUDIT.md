# Independent directed Paper BUY financial boundary review

**Final verdict: ACCEPTED for the pure financial planning boundary at the final
artifact hashes below.** F1, F2 and C1 were resolved and independently rechecked.
This verdict does not authorize acquisition, issuance, execution or broker access.

Review date: 2026-11-18. Reviewer: independent financial-boundary review agent
assigned by the parent task. This is a directed code/contract review, not an
account attestation, financial-funding approval or execution authorization.

## Exact reviewed scope

Working tree: `/private/tmp/alphaforge-real-paper-buy-v1`.
Git baseline: `79d342757884aee07fa43dabd6171685ca6fb718`.
The following uncommitted artifacts were reviewed by SHA-256:

| Artifact | SHA-256 |
| --- | --- |
| `src/alphaforge/ibkr/paper_buy_financial.py` | `469e808f5d78d1d6124cc3a0ed26398efe7c68b88eeeeb6717da02fbfd9e8e39` |
| `tests/test_ibkr_paper_buy_financial.py` | `011c7a3015b7e62d68adf7e95d54e8b247f8a559143ce2aa42e2eca85a181877` |
| `docs/IBKR_PAPER_BUY_FINANCIAL_V1.md` | `194dec399ad44ec442cf36528de211211053ae2aff1681b8b36c52f829909c6a` |

The existing `financial_coverage.py`, `execution_admission.py`,
`supervised_exposure.py` and `supervised_lifecycle.py` had no working-tree diff.
Native acquisition, durable reservation ownership, issuer construction, approval
authentication, SDK order construction, transport and actual account state are
outside this review. The reviewer made no broker connection and sent no order.

## Initial result: changes required

The distinct profile is a defensible *planning-consistency* objective when its
unauthenticated owner premises and unknown background/future obligations remain
explicit. It does not satisfy the old D2/D4 independent proof objectives. This
initial implementation is not accepted until the following findings are resolved.

### F1 — MEDIUM: fractional-cent commitments can pass without conservative rounding

The assessor compares raw supported price decimals directly to raw cash. The
repository accepts four-decimal prices. An independently executed synthetic
probe with limit `100.0001`, fee reserve `5`, maximum risk `105.01`, and each cash
field `105.0001` returned `ELIGIBLE_UNDER_PAPER_PREMISES` with planned debit and
capacity both `105.0001`. Conservative cent arithmetic requires planned debit
`105.01` and observed capacity `105.00`, so this case must reject. Round gross
obligations and retained reservations upward separately, cash capacity downward,
and expose the same conservative values in the report. Add boundary regression
tests, including equality, one-cent excess and isolated Decimal-context behavior.

### F2 — MEDIUM: report authority and proof semantics are caller-settable fields

`PaperCashAssessment` declares `funding_admitted`, `execution_authorized`,
`authenticated`, `d2_proof`, `d4_proof` and `fee_semantics` as dataclass constructor
fields. An independent synthetic probe successfully used `dataclasses.replace`
to set all three authority flags to true. No execution consumer exists in the
reviewed scope, so this is not a demonstrated order-send bypass. It nevertheless
violates the permanent negative-authority contract and creates an avoidable
integration hazard. Use fixed properties, consistent with the old report types,
and test that constructors/replacement cannot override those semantics.

### C1 — budget scope clarification required

The implementation constrains only the new debit by `maximum_risk`; retained
commitments and known obligations are constrained by the separate USD 2,000 and
cash ceiling. A synthetic case with debit/maximum risk `105` and retained
reservations `895` passed. If `maximum_risk` is the owner's experiment budget,
include it in the minimum capacity before subtracting existing commitments. If
it means a per-order ceiling instead, explicitly name/document that scope and
retain a separately bound aggregate experiment budget. Avoid presenting a
per-order limit as an aggregate risk limit.

## Actual verification

Executed from the reviewed working tree:

```text
PYTHONPATH=src /Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -m pytest -q tests/test_ibkr_paper_buy_financial.py tests/test_ibkr_financial_coverage.py tests/test_ibkr_financial_coverage_m301.py
```

Result: **239 passed**, one existing `exchange_calendars`/NumPy timedelta
deprecation warning, in 1.80 seconds. The two F1/F2 probes and C1 example above
were run independently after these tests. Passing existing tests did not detect
the findings. No live-network call was used as a unit test. No full-suite result
is claimed by this review.

## Preserved external boundaries

The owner premises are statements about the present TWS display and exclusive
use, not proof of broker-enforced cash-account restrictions or global activity
absence. USD base denomination alone does not prove USD cash availability.
Observed account summaries can contain cached values; a fresh receipt cannot
certify their underlying age. The proposed positive fee reserve is a planning
allocation, not a guaranteed applicable fee upper bound. Unknown/corrected fees
cannot justify releasing reservations, retrying or granting a SELL permission.

The design references current official [account summary documentation](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary),
[account updates](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/updates),
[open orders](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/open-orders)
and [commission reports](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/commission-and-fees-report).
These describe API scope and semantics, not the state or permissions of any actual
account. Financial-contract acceptance must remain separate from acquisition,
issuer and execution acceptance, and from exact owner runtime approval.

## Remediation and final directed acceptance

The reviewer reread the changed implementation, tests and semantics document.
Final reviewed artifact SHA-256 values:

| Artifact | SHA-256 |
| --- | --- |
| `src/alphaforge/ibkr/paper_buy_financial.py` | `915eb442102f1ad02f4cd57cf9203ad1aeb39e883d01951144bbe61f77ac0ef0` |
| `tests/test_ibkr_paper_buy_financial.py` | `d07b19a6e42a5ebe902c893e3edb561c6913b09ce2ca832f1096cc127a0067ac` |
| `docs/IBKR_PAPER_BUY_FINANCIAL_V1.md` | `09366f564e422f96e4cedbd10530b68a002e4be6366208564ebf34f47bf23bc0` |

- F1 is closed: planned debit and each gross commitment round upward to cents;
  the minimum cash/budget capacity rounds downward. The original failing
  fractional-cent example now rejects. The report exposes the conservative
  amounts used by the assessment.
- F2 is closed: authority, D2/D4 and fee-semantics values are fixed properties,
  absent from constructor fields. The six new replacement tests reject attempts
  to set them through dataclass construction.
- C1 is closed: `maximum_risk` now participates in the minimum capacity and
  constrains existing reservations and known obligations as well as the proposed
  debit. The document explicitly describes this aggregate scope.

The reviewer reran the exact pytest command recorded above: **246 passed**, one
unchanged third-party deprecation warning, in 1.84 seconds. This comprises 40 new
profile tests and 206 existing coverage regressions. The reviewer additionally
ran **16 independent synthetic boundary probes**, all passing: duplicate and
wrong-currency tags, unknown/negative obligations, negative/nonfinite retained
amounts, future/expired premises, absent premises, invalid hash, boolean position
count, aggregate budget exhaustion, fractional-cent cash rejection, isolated
Decimal context with precision 2 and Inexact/Rounded traps, and separately rounded
gross commitment equality/excess. These probes were executed in memory, not
added to the implementation or test files.

The accepted statement is narrowly: given the exact supplied observations and
explicit unauthenticated premises, the pure function enforces its conservative
USD planning-cap inequality and reports no funding/authentication/execution
authority. Old independent D2/D4 proof stays INDETERMINATE. There are no remaining
blocking findings within this reviewed pure boundary.

An integration may recompute and use this inequality under the same explicit
profile, but cannot treat this report, a caller-supplied source hash, empty
snapshot or an owner-premise tuple as authenticated acquisition, genuine consent
or a permit. Acquisition must establish retained callback scope; the issuer must
bind exact reviewed content and freshness, own durable reservations and enforce
the independently reviewed order/approval authority. BUY/LMT/DAY/RTH constants,
market tick/session/quote validation, risk checks, stop/revocation, uncertain-send
recovery and reservation release require their own integration review. This
acceptance does not establish those separate facts, close future fee finality,
permit a guaranteed-cap claim or authorize any real Paper attempt.
