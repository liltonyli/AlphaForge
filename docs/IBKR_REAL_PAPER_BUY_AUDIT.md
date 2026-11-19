# Independent directed Real Paper BUY execution review

**Final verdict: ACCEPTED for the default-disabled software boundary at the
artifact hashes below.** No blocking finding remains in this directed scope.
This is not authorization to connect to TWS, change its settings, place a Paper
order, merge a PR, or use a Live account.

Review date: 2026-11-18. Requested reviewer configuration: **Astra / high**.
The parent assigned a separate execution-boundary review agent. Independence here
means a distinct technical reviewer, independent source inspection and independently
executed synthetic probes; it does not claim a separate human identity, account
owner, financial approver, or independently attested model-routing identity. The
reviewer did not implement or edit the execution source or its tests. Findings
were sent to the implementing agent, then its fixes were rechecked.

## Exact scope

Working tree: `/private/tmp/alphaforge-real-paper-buy-v1`.
Git baseline: `031b2242af3660160e55048aec0b3e0b46f43450`.
The reviewed additions were uncommitted at the final hash capture.

| Artifact | Final SHA-256 |
| --- | --- |
| `src/alphaforge/ibkr/paper_buy.py` | `95d695a29cfcfaf736486e9a229c58669b251b4294b116312cfe306478bab3cd` |
| `src/alphaforge/ibkr/paper_buy_runtime.py` | `2ffa1a019ac3157c82486f9d464457ad317fbf8c6c6b346549e9cdaf94ed23d3` |
| `src/alphaforge/ibkr/sdk_boundary.py` | `7ca0e70eea9e3d540a445d1f01441fb252a8b9fd9fac41cc759327b6a958ca56` |
| `tools/ibkr_paper_buy_once.py` | `d595bc838b7b6222b33200a21def961988975313d68c7b2c89a23d0d811352c3` |
| `tests/test_ibkr_paper_buy.py` | `9b77645dda37f292834640ccbbb2fb5325200de58498284b87c037d3836dad1f` |
| `tests/test_ibkr_paper_buy_wire.py` | `b3fa9a7045d50758360511d12ed9621cf91277e6fd147bd76bd81d9d23c68f80` |
| `docs/IBKR_REAL_PAPER_BUY_V1.md` | `051a18072364a5a0ae9d4c6e36defea380db7a8e3305446b5b7131ae7fea1c7e` |

The separately accepted pure financial contract is recorded in
[IBKR_PAPER_BUY_FINANCIAL_AUDIT.md](IBKR_PAPER_BUY_FINANCIAL_AUDIT.md).
This review covers its new runtime integration, exact-order issuer, acquisition
scope, approval and physical-write guards, durable uncertainty, native evidence,
recovery presentation and separate launcher. It does not reopen M1-M6 or claim
new acceptance of their entire implementation. The shared SDK diff only replaces
the existing literal six-frame bound with a class default of six; the new BUY
subclass overrides it without changing the old method/message allowlists.
CI configuration and later PROGRESS edits are outside this hash table.

## Findings and verified remediation

The initial implementation required changes. The following are closed findings,
not hypothetical residual blockers.

1. **Late activity could bypass the frozen empty snapshot.** Initially,
   `CashObservation` was captured once, while later position/open-order callbacks
   could leave `ready()` true. An independent synthetic probe admitted the old
   zero-count observation after adding a position and an order with an ID below
   `nextValidId`. Final runtime reviews explicitly require both activity lists to
   remain empty. An independent full FakeSocket probe injected a valid Position
   protobuf after the initial snapshot: it raised `buy_readiness_changed`, emitted
   no placeOrder frame, and recovered as NOT_SENT/recovery-only.
2. **Approval was checked before SDK handoff, but not at physical writes.** The
   activation now checks the lease, permanent stop fence, source digest, binding,
   and approval's UTC/monotonic expiry at every placeOrder socket write, including
   partial writes. Approval expiry is also bounded by the frozen financial and
   quote expiry; the slot rejects approvals that outlive either. Independent
   probes verified clipping to each of those two evidence deadlines. The final
   tests include denial before the first order byte and a partial-write failure
   with no second invocation.
3. **Response acquisition was not tied to its request.** A packet acquired before
   a corresponding request completed could initially be decoded later as fresh
   request evidence. The runtime now checks the packet's first retained wire
   record against the exact request's completed write receipt. Missing, early and
   unrequested packets reject. Request/decode/pairing failures are latched into
   durable failure diagnostics instead of disappearing when a packet is removed
   from the queue.
4. **Classic native source evidence was omitted.** The initial wrapper did not
   install the existing native classic-token hook, and the retained native subset
   omitted its records. Final capture and replay include `nativeClassicFields`
   and reuse existing correspondence validation. Full orchestration tests now
   exercise actual official classic execution/fee decoding as well as protobuf
   acquisition and order-status callbacks.
5. **Native replay's default ten-second deadline made normal completion
   unsatisfiable.** Acquisition began before connection, while the runtime then
   collected another ten seconds after send. The initial DEFAULT_LIMITS therefore
   always expired on that normal path. A direct independent probe confirmed the
   deadline finding at ten seconds plus one nanosecond. Final acquisition, native
   journal and reconciliation consistently use the bounded sixty-second BUY
   limits. Normal full flows lasting more than ten seconds now reconcile.
6. **Teardown faults and reconciliation conflicts could be lost or downgraded.**
   Native persistence previously ran before close and supplied no transport
   problems; the returned state could precede teardown. Final evidence is recorded
   after close, includes reader/pending-ingress/capture findings, and carries those
   findings into native replay. Native or reconciliation conflicts, and observed
   fee/price budget breaches, take precedence over optimistic lifecycle labels.
   The close-fault matrix preserves CONFLICT and all reservations.
7. **Official SDK helper aliases blocked contract acquisition.** The independent
   full-flow test initially failed at `reqContractDetails`, whose official helper
   is named `reqContractDataProtoBuf`. Equivalent market-data aliases also need
   their actual names. Final guarded aliases only run during the matching allowed
   operation. Successful full flows prove the actual encoder path is reachable.
8. **Quote-pair age used the newest side.** A newer bid could initially refresh an
   older ask's apparent age. Final capture retains both acquisition times and uses
   the older one. A short streaming request is canceled after obtaining both
   sides; the frozen quote has an explicit thirty-second receipt-age limit.
9. **Submitted followed by Cancelled remained OPEN/PENDING.** The initial status
   projection tested whether any historical status was Submitted before checking
   cancellation. Final no-fill/no-conflict projection uses the latest validated
   status. The final Submitted-to-Cancelled test was independently rerun and
   returns REJECTED_OR_CANCELLED.

Additional reviewed hardening: outgoing official protobuf bytes must equal the
precomputed exact order payload, preventing mutable SDK-object changes; the
canonical slot uses the OS account home rather than environment HOME; monetary
checks isolate Decimal context and the one-share reservation preserves the exact
limit; recovery projects journal changes and requires checkpoint equality while
retaining principal and fee reservations. The separate acknowledgment field does
not turn a socket return into a fill or grant further trading authority.

One preliminary reviewer suggestion about cent rounding of the existing
`OrderRecord.reserved_cash` was withdrawn after direct inspection and a synthetic
probe showed that property retains the exact amount. It is not an outstanding
finding and no acceptance depends on that incorrect suggestion.

## Actual independent verification

All execution probes used fictional accounts, contracts and data. Python audit
hooks rejected real socket operations. Official SDK 1052.1 was staged from the
existing pinned local source. The reviewer did not invoke the real `--execute`
launcher, open a broker connection, send a real order, purchase anything or edit
TWS settings. Full-flow tests replace the controlling-terminal method and socket
factory inside a socket-denied process; they do not establish real consent.

The candidate's three-file matrix was independently executed:

```text
/Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv/bin/python -I \
  tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient' \
  tests/test_ibkr_paper_buy_financial.py tests/test_ibkr_paper_buy.py \
  tests/test_ibkr_paper_buy_wire.py
```

Result: **89 passed in 101.64 seconds**. This covers admission/expiry, exact order
encoding, crash-before/after declaration, retained reservations, no resend,
native submitted/lost/cancelled/filled/partial/missing-fee/duplicate/conflicting-fee
and excessive-fee cases, late activity, close faults, request windows and
physical-write failures. After the final status-ordering amendment, its changed
Submitted-to-Cancelled scenario was separately rerun: **1 passed in 10.21 seconds**.
The final core file, including the last checkpoint-tampering regression, was
separately rerun: **22 passed in 0.10 seconds**.
The final inspection-only launcher addition was independently probed as described
below. These targeted checks, rather than an unclaimed second full-matrix run,
cover those last amendments.

Existing `test_ibkr_runtime.py`, `test_ibkr_wire.py` and
`test_ibkr_runtime_lease.py` were independently run in isolated Python with a
socket-denying audit hook and without preloading the SDK: **104 passed in 2.04
seconds**, with one existing exchange_calendars/NumPy deprecation warning.
An earlier attempt incorrectly used the SDK-staging harness for those ordinary
tests: 103 passed and one import-isolation assertion failed because that harness
itself had preloaded `ibapi.client`. The appropriate non-staging rerun above passed;
no product code was changed for that harness mismatch.

Further independent probes verified: the late-position rejection described
above; both earliest-evidence approval deadlines; precision-two preservation of
the one-share reservation; default `--describe` output; and `--inspect-state`
against a synthetic canonical slot with a conflicting HOME variable. Inspection
returned only its six documented state flags, no account identifier, and no
execution permission. The initial late-position and replay-deadline defects were
also independently reproduced before remediation.

Ruff check and Ruff format check passed for the four implementation/launcher files
and two new execution test files: **all checks passed; six files formatted**.
No full-repository test or CI result is asserted by this independent report.

## Narrow post-acceptance contract amendment

The implementer subsequently identified that the accepted proposal grammar also
allows STK multiplier `"1"`, while `_sdk_order` previously left the SDK object's
multiplier at its empty default. The final hash table above supersedes the prior
runtime hash `ec521da1766407b4d7b324ebbe622677db69fd6b8c848b7d2c706a54aa007193`
and wire-test hash `528d7c14be60919ace3094097ab0bb523674d2dbec1ea07bbef05bcd64bab8e0`.
All other artifact hashes remained unchanged.

**Amendment verdict: ACCEPTED.** The reviewer independently inspected the narrow
delta: the SDK contract now copies the proposal multiplier, and contract-details
admission compares exchange and multiplier as well as its previous identity
fields. A mismatch rejects before order issuance. This preserves the exact
contract rather than silently dropping an approved field.

The reviewer independently reran the added
`test_native_contract_multiplier_is_encoded_exactly` and the full submitted
orchestration scenario under the same pinned-SDK/socket-denying harness:
**2 passed in 10.16 seconds**. A separate synthetic probe used the official
`createPlaceOrderRequestProto`: multiplier `"1"` produces an explicitly present
protobuf double `1.0`, and the official decoder's formatting returns canonical
string `"1"`; exchange remains `SMART`. Thus the actual encoder representation,
not only the Python contract object, was checked. Ruff check and format check
passed for both amended files. No other matrix was rerun for this bounded delta,
and no real connection, launcher execution or order was performed.

## Acceptance boundaries and remaining external conditions

The accepted property is a single, default-disabled, exact one-share Paper
BUY/LMT/DAY/outsideRth=false issuer under the documented trusted local single-owner
deployment model. Durable declaration precedes SDK handoff, uncertainty never
permits resend, and every outcome retains reservations. Recovery and inspection
cannot send or resume. Existing read-only capabilities are not promoted into
execution authority.

DU/DUR syntax, port 7497 and callback equality do not cryptographically prove
Paper. Current Paper login, exclusive use, current all-USD cash and no hidden
obligations remain explicit owner premises. Receipt freshness does not establish
the underlying age of cached broker balances. Future fees, settlement, global
activity completeness and later SELL eligibility remain unproven; D2/D4 stay
INDETERMINATE. A fee reserve is not an enforceable fee cap. FILLED_OBSERVED is an
observation label, not final settlement or permission to release reservations.

Actual deployment, entitlement, account state, source selection, manual TWS
settings, a real connection and one exact order each still require the separately
documented owner actions and runtime consent. An open limit order can outlive the
local observation process; Stop is not broker cancellation. There is no automatic
repeat, reconnect, retirement, SELL or live-broker capability in this acceptance.
