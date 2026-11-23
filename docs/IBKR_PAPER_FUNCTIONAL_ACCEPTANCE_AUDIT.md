# Independent incremental safety audit: Paper Functional Acceptance V1

Audit date: 2026-11-23. Base commit:
`759ffdad21bb7e1d860c0d73e42ceb9cb4f4436c`.
Reviewer: independent Astra audit thread. The reviewer made no production edits.

## Decision and scope

**The incremental offline software audit passes for the exact source identity
below, with no blocking implementation finding identified.** The reviewer
observed the independent tests, developer functional tests and actual-launcher
synthetic PTY cases pass. This is not approval of an actual connection, order,
closure, or strict financial contract; the external blockers remain unresolved.

The review covers the explicit functional profile, native capacity admission,
exact SPY scope, XNYS timing guards, canonical successor restriction, frozen
approval/recovery semantics, and the source-pinned Owner launcher. Existing BUY,
Stop arbitration, SDK encoding, SQLite and native reconciliation code was read
at integration points; this is not a repeated audit of the unchanged engine.

The reviewer independently read the production diff, the new calendar module,
the affected tests and subprocess harness. The developer's assertions were not
used as test evidence. Independent adversarial tests are in
`tests/test_ibkr_paper_functional_audit.py`. All state used in this audit was
explicitly synthetic and temporary. No actual Canonical Slot, private history,
real TWS session, brokerage socket, order, or closure was read or changed.

## Findings

1. **Default and scope remain separate.** The launcher requires the explicit
   functional selector together with `--execute-successor`. The runtime checks
   successor mode and the fixed canonical root before source/terminal/lease or
   transport work. The original strict financial profile remains the default;
   its fields, premises and evidence digest shape remain unchanged. The new
   profile additionally requires exact SPY conId 756733, STK/USD/SMART/ARCA and
   empty multiplier. Existing one-share, BUY/LMT/DAY, positive reserve and
   maximum-USD-2,000 checks are reused.
2. **Native capacity is not settlement proof.** Only AvailableFunds and
   TotalCashValue are accepted, with exact request/account/currency, no
   duplicate or extra tags, complete current observation streams and empty
   positions/open orders. Both values must independently be positive and cover
   the fee-inclusive debit within the ceiling. Missing SettledCash is neither
   filled nor relabeled. Session/client/time bindings remain enforced. The
   review, recovery and final successful functional launcher output explicitly
   retain NOT_VERIFIED for settlement and financing and false for strict pass.
3. **Calendar admission reaches the physical write guard.** The new XNYS guard
   rejects holidays, weekends, pre-open times and the exact exclusive close,
   including early closes and DST. The runtime's existing placeOrder activation
   callback invokes approval revalidation, which now checks RTH; existing
   FramedConnection calls this hook before each physical send. Independent
   tests moved the clock across early close after durable declaration, between
   serialization/admission and the first physical write, and after exactly one
   physical byte. These cases reject at the expected guard, never form a
   complete order frame and cannot retry. The one-byte case remains ambiguous
   and retains its reservation.
4. **Profile and claims survive the journal boundary.** The functional profile
   is frozen in the successor header and final review digest. Replay rejects
   mismatched/unknown profiles and promoted settlement/strict-pass claims. The
   successor adapter continues to enforce an immutable header and original
   history prefix. Recovery is read-only, retains reservations and does not
   authorize execution. Existing closure-plus-fresh-successor logic is reused;
   changing client, worktree or source pin does not authorize replacing the
   supported launcher's canonical database.
5. **No blocking incremental finding remains identified.** This is a bounded
   software review, not a claim that malicious same-process Python code cannot
   monkeypatch internals. Supported production launchers expose no test root,
   FakeSocket, imported approval or automatic retry option. The separate test
   harness substitutes these seams only under socket denial and synthetic-root
   marker checks.

## Independent adversarial coverage

The 53 independent cases include exact-contract narrowing, individual zero or
insufficient native balances, duplicate/extra/missing/aliased tags, BASE versus
USD currency, account/client/session mismatches, stale/future observations,
missing completion markers, existing activity, fee-inclusive ceiling rounding,
strict-default separation, XNYS open/close/holiday/DST boundaries, profile/header
downgrades, forbidden VERIFIED/PASS claims, fresh-slot/alternate-root rejection,
native callback request/account/currency corruption and post-end updates.

Expected exception literals are asserted rather than merely expecting any
exception. At runtime, the audit checks the precise underlying exception
context because the existing failure-stage wrapper intentionally emits a
fixed public error. For the two physical write cases, the pinned SDK reports
the send exception through its error callback; tests additionally require the
underlying `functional_rth_required`, exact physical byte count, absent complete
order frame, consumed attempt and retained recovered reservations.

## Commands and observed results

Working directory: `/private/tmp/alphaforge-paper-functional-v1`.
Python 3.12.16; pytest 9.2.0; Ruff 0.17.4; exchange-calendars 4.13.2;
pandas 2.3.3; NumPy 2.5.4; protobuf 7.36.2. SDK source was the locally pinned
IBKR 1052.01 Python client (staged as 1052.1 by the existing verifier).

```sh
.venv/bin/ruff check tests/test_ibkr_paper_functional_audit.py
.venv/bin/ruff format --check tests/test_ibkr_paper_functional_audit.py
```

Both passed. The independent suite also passed separately under the verifier's
process-wide Python socket audit denial: **53 passed**, 16 upstream calendar
DeprecationWarnings, in 0.41 seconds.

```sh
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  .venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient' \
  tests/test_ibkr_paper_functional_audit.py \
  tests/test_ibkr_paper_functional_acceptance.py \
  tests/test_ibkr_paper_buy_workflow.py::test_fresh_processes_use_real_controlling_tty_and_fake_transport
```

Combined result: **103 passed**, 33 upstream calendar DeprecationWarnings,
in **102.49 seconds**, exit code 0. This command runs the independent cases, developer
functional cases, and all four strict/functional success/interruption PTY cases
inside macOS network denial plus Python socket denial. The PTY cases invoke the
actual launcher in isolated subprocesses with an actual controlling terminal,
but fictional account data, temporary canonical location and FakeSocket. Their
RTH input is a fixed synthetic open timestamp; independent real-calendar and
physical-write tests above cover clock boundaries separately.

The developer then added invalid-selector cases to the default-inert launcher
test without changing production source or the PTY cases. The reviewer inspected
the final delta and ran the same OS/Python network-denying command with selection
`tests/test_ibkr_paper_buy_workflow.py::test_default_launcher_is_inert_and_has_no_authorization_flags`:
**1 passed in 0.06 seconds**, exit code 0. The final file hash is recorded below.

The sandbox profile used here denies network operations; it does **not** add
filesystem denial rules for real private roots. Private-state isolation came
from reviewed synthetic fixtures, temporary paths and the subprocess marker
checks. No claim of OS-enforced private-root denial is made.

An initial attempt to nest sandbox-exec inside the managed filesystem sandbox
failed before Python with `sandbox_apply: Operation not permitted`; scoped
approval subsequently allowed execution with OS network denial. One malformed
verification command containing unsupported `-k` exited at argparse before any
test. Neither invocation is counted as validation. During independent-test
development, one synthetic monotonic clock and expectations around existing
exception wrapping were corrected; these required no production changes.

## Source and test identity

The reviewer independently recomputed the launcher's complete source inventory:

`95866b6001c42b69d8c99f3b62db6768ebf9e860d25be17fa276cb5d231fc9f1`

This covers every `src/**/*.py` and `tools/**/*.py`, plus pyproject.toml and
uv.lock, using the existing launcher algorithm. It is a source identity, not
Owner authorization. The synthetic process helper is included in this inventory.

| Reviewed production file | SHA-256 |
| --- | --- |
| src/alphaforge/ibkr/paper_buy.py | e479263aba1e3e396f0d9f0ad67ea0bfe21825dabba6aad5e405feaaf1227a0c |
| src/alphaforge/ibkr/paper_buy_financial.py | 235ee26e7654153efef72b7bd23ba71ba0d9217b145abddf167199ffbd1c45bb |
| src/alphaforge/ibkr/paper_buy_runtime.py | d998be645dc35ed618dc74e30ef9bc7127d2810312652292d8cdbc997b8fc904 |
| src/alphaforge/ibkr/paper_buy_successor.py | 4606e0e2719cf0feac6a80b7c753f5e9b6fe509c320a3369c14429b61c7106c2 |
| src/alphaforge/ibkr/paper_functional_acceptance.py | a2e7a3edb82f9c547eb68dd169d8d309b4ba1696ae7312bf31b4a765aecd64a4 |
| tools/ibkr_paper_buy_workflow.py | c9d4caf7bb165b6405cb488e0a7feb942493aa960e208c3f86c0fcfe71ea9efc |

| Reviewed verification artifact | SHA-256 |
| --- | --- |
| tools/verify_ibkr_paper_workflow_process.py | e93ff5e270187868eb162ce3c95d0530b2e157b6071adf39ab7f82626b2aee61 |
| tests/test_ibkr_paper_functional_audit.py | 154025bcc2a85c61cb3971892bce0a2e496f935d496c078210a1648325e7af6b |
| tests/test_ibkr_paper_functional_acceptance.py | 8b799864ee5fa4a9837990bb9be23e3e7221959cb1b264a4a4e1e3c15f201bca |
| tests/test_ibkr_paper_buy_wire.py | 18575f3762bde12787bf7d512798edeaed1323841619c35561159c05006c19e3 |
| tests/test_ibkr_paper_buy_workflow.py | 51a0ecde61a8301c931df4fa6ec9dce37de26792862f95b3846751dca0bc5089 |
| uv.lock | 5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57 |

## Open limitations and external blockers

- **Actual history and authorization remain unresolved.** No actual historical
  Broker order/execution originals or closure authority were provided. The
  previous #80 history remains subject to
  [the existing history requirements](IBKR_PAPER_BUY_HISTORY_COMPATIBILITY.md).
  This audit did not inspect or close that real state, and passing tests cannot
  establish its eligibility. Any real Paper connection/order requires separate
  authorization and the unchanged prerequisite closure/fresh-consent workflow.
- **Financial semantics remain unverified.** AvailableFunds can represent
  financing capacity, and TotalCashValue may include unsettled cash. Positive
  values do not prove settled purchasing power, absence of financing, complete
  historical activity, or a strict financial-contract pass. Owner premises are
  attestations, not broker evidence. The fee reserve is a planning reserve, not
  a guaranteed maximum actual commission. The local XNYS schedule does not
  establish real-time exchange availability or account for unscheduled halts.
- **Public diagnostics are deliberately coarse.** Newly introduced functional
  rejection literals are not in the existing safe-code allowlist and can become
  `unexpected_failure`; the workflow CLI itself emits a uniform safe stop
  message. Physical-send guard failure can be wrapped by the SDK as
  `buy_broker_error`. Tests establish the underlying causes and fail-closed
  behavior; precise user-facing operational diagnostics remain a limitation.
- **Synthetic verification is not real brokerage acceptance.** The SDK encoding,
  fake byte streams, journals and TTY flow were exercised; no actual account
  identity/capacity, fills, settlement, financing, broker report completeness,
  market-data entitlement or production environment readiness was verified.
  DeprecationWarnings originate in the locked calendar dependency and do not
  establish a current test failure.

## Independently checked official financial sources

The reviewer opened these official pages on 2026-11-23:

- [IBKR Account Summary](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary):
  distinguishes trade-time TotalCashValue from settlement-related SettledCash;
  describes requested summary tags and callbacks.
- [IBKR Available Funds versus Buying Power](https://www.interactivebrokers.com/support/faq/content/difference-between-available-funds-buying-49267121):
  describes securities AvailableFunds as equity with loan value less initial
  margin, so it cannot universally be treated as settled cash.
- [IBKR Cash Up Front restriction](https://www.interactivebrokers.com/support/faq/content/cash-up-front-restriction-affect-711831329):
  explicitly distinguishes TotalCashValue containing settled and unsettled
  funds. Statements about restricted cash accounts do not establish this
  candidate account's type or restrictions.
