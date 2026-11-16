# Offline supervised order lifecycle V1

Status: targeted M4-A01/A02 remediation, pending independent re-audit.
The independent audit of `18f12f67bf032913cfd432f32b98857aa6fe56ba` returned
**Security Acceptance: FAIL / PR DELIVERY: NO-GO**. That historical verdict and
its HIGH/MEDIUM findings are preserved; local corrections do not grant acceptance.
Funding Admission: **NO-GO**. Paper Execution: **NO-GO**. Live Trading: **NO-GO**.
The Supervised Exposure ADR remains **PROPOSED / NOT ACCEPTED**. D2/D4 positive
funding admission and independent proof remain unavailable. This module creates
no accepted financial profile and changes no existing financial contract.

## Verified starting point and integration gaps

Base: `1b247b2776ca70f776ab4579122034f2fbe04486`. Before implementation, GitHub
main matched that SHA, PR #64 was merged to it, and post-merge push CI run
[43808922212](https://github.com/liltonyli/AlphaForge/actions/runs/43808922212)
completed successfully, including Tests and Ruff job `133105972005`.
The independent branch is `feature/ibkr-supervised-order-lifecycle-v1` at
`/private/tmp/alphaforge-ibkr-supervised-order-lifecycle-v1`.

Inspection found these existing capabilities and gaps before implementation:

| Existing component | Existing behavior | Integration decision |
| --- | --- | --- |
| `ibkr.supervised_exposure` | Exact M1 content hashing, round/side/history/exposure and Risk consistency | Recompute raw claims; no issuer or financial approval inferred |
| `ibkr.execution_admission` | Candidate, account, ownership, local zero-inventory and fee scope consistency | Reuse original evaluator and require synthetic declared consistency |
| `ibkr.financial_coverage` | D2/D4 declared coverage; independent proofs permanently indeterminate | Require existing-contract/D2-scope/D4-scope checks; preserve both proof gaps |
| `ibkr.paper_readiness`, `config_evidence` | Source bytes, H1 raw callback, identity/session/time consistency | Recompute from original sources and pinned schema; Paper/runtime remain unknown |
| `paper.fake_models` / `fake_execution` | PreparedOrder, OperatorApproval, FakePermit, Risk reservations, stop/revocation, conservative response handling | Reuse unchanged; add outer exact packet/slot binding |
| `paper.durable_execution` / `storage` | Canonical SQLite lease, journal, checkpoint, one key, pre-send barrier and deterministic recovery | Reuse unchanged; M4-only subclass versions additional final validation/admission traces, no new tables or economic ledger |
| `paper.dispatch_control` | Shared short-lock Stop/admission arbitration | Reuse unchanged for permanent single-slot Stop fencing; no rearm/ticket-completion promise after Stop |
| `paper.one_time_permit` / `owner_session` | Identity-only volatile registry; owned session and consumed capability pattern | Reuse registry directly; keep private canonical core ownership. HTTP owner session is BUY-only and tied to a different profile, so do not adopt it |
| `paper.coordination` | Existing BUY-only readiness coordinator and durable plan | Inspect its persistence/last-chance pattern; do not modify its Alpaca-oriented types to accept IBKR SELL or unverified financial reports |
| IBKR native evidence/persistence | Quarantined supplied native receipts, identity/order/fee checks; no booking/release authority | Preserve unchanged. Do not manufacture native fills from fake acknowledgements or import them into the Risk ledger |

The new integration is `ibkr.supervised_lifecycle`: a fresh, single-slot
`SupervisedSimulation`, pure content helpers, and recovery-only `SimulationRecovery`.
It deliberately has no transport factory, network endpoint activation, real
permit conversion, public rearm after invalidation, account reconciliation,
retry, query loop, resubmit or cancel API.

## Synthetic scope and identity

A `SimulationPlan` carries original M1/M2/M3 inputs, not cached reports. All
provenances must explicitly be SYNTHETIC. Known blockers, missing inputs,
unsupported sources, source-byte disagreement, invalidations and incomplete
financial scopes reject the simulation. Only independent authentication/proof
gaps that the existing evaluators permanently retain are allowed to remain
unverified in this fake-only exercise; they never become positive authority.

The established fake journal requires a UUID account, whereas IBKR claims use a
Paper account label. `initial_binding` explicitly describes their synthetic
association: the lease fingerprint includes the canonical fake UUID, database
ID, absolute path, owner and epoch. The plan includes the Paper label and the
same database/owner/lease binding. This is a fictional mapping, not a production
account mapper or proof of ownership. No original account validator is weakened.
The initial evidence database revision is zero, before journal commands. Later
revisions are the existing canonical store's exact expected-row comparisons;
the input revision is never relabeled as a newly observed Broker snapshot.

Creation checks the supplied unreserved synthetic account against declared
cash, simulated cap, holdings, quote, observation time and equity. Original
financial observations remain snapshots. During this one-slot lifecycle only
the known local preparation adds reservations; it is not a new Broker balance.
The original Risk core remains the sole reservation owner.

## Preparation, consent and handoff

1. `create` validates original evidence before creating a fresh database. The
   initial Kill Switch is ON. `enable_simulation` is explicit and usable once.
2. `prepare` recomputes current evidence and invokes the original Risk and durable
   preparation. The actual timestamp must match the supplied preparation claim.
   Duplicate keys/preparation, even identical, are rejected by this outer API.
3. The caller supplies a `SyntheticApproval` with the existing M1 `ApprovalClaim`
   plus operator ID and a content digest over the complete plan fingerprint,
   exact PreparedOrder (IDs, key, intent, price, quantity, fees, timestamp),
   operator and approval claim. The M1 digest independently binds the round slot,
   full account/session/owner/lease/policy/history content and consent timing.
   Hash helpers are pure; they neither issue consent nor call a transport.
4. `approve` checks both content bindings and raw evidence. It persists an existing
   `OperatorApproval`: consent ID is the full synthetic approval digest and policy
   version is the complete plan fingerprint. It returns an existing volatile
   `OneTimePermit` associated with the existing internal FakePermit. Neither
   object is an IBKR executable issuer. An attempted ambiguous authorization
   cannot be reissued in the session.
5. `dispatch` consumes that outer permit before any handoff attempt, checks exact
   order/evidence/owner/database state, and calls the original durable dispatch.
   SQLite START and PREPARED declaration barriers precede final admission. The
   original core checks owner lease, revision, revocation, freshness and approval
   after blocking locks/persistence. The M4 adapter then performs fresh final M3
   evaluation and deadline checks before shared Stop/admission arbitration.
6. STOP, revoke, close and explicit lifecycle invalidation permanently fence the
   shared `DispatchControl` before waiting for the writer lock. **Stop wins G:
   zero emissions. Admission wins G: at most one emission, even if Stop arrives
   before the Fake sent-list append.** A later Stop cannot retract admission or
   relabel a possible send NOT_SENT. See the exact ordering below.
   Unknown/malformed outcomes retain original cash/share/fee reservations and
   require STOP. Terminal status, timeout and fake fill observations never release
   those reservations. No automatic retry or recovery dispatch exists.

Callers receive copies of prepared orders, protecting canonical order contents
from accidental object mutation. Plan and accepted consent are privately copied.
This remains trusted local Python: it is not a sandbox against arbitrary code
that edits private fields, monkeypatches types or controls all clocks/files.

## M4-A01: complete original financial freshness

The unchanged `financial_coverage.assess_financial_coverage` remains authoritative.
For **each** D2/D4 coverage source, M3's source-age boundary is:

```text
age_limit = min(budget_policy.max_age, budget_policy.limits.max_state_age)
source_age_expiry = min(source.provenance.started_at, source.covered_from) + age_limit
source_expiry = min(source.provenance.expires_at, source_age_expiry)
```

`covered_from` is an age origin, not an expiry and not a timestamp to refresh.
The M4 deadline now includes every such boundary alongside original M1/M2,
policy, quote, provenance, session and approval deadlines. `now == expiry`
rejects. Approval expiry cannot exceed the corrected earliest UTC boundary.
Its monotonic projection uses the supplied consistent clock pair, never a new
approval TTL or tolerance extension. Original M2 monotonic expiries also remain
binding.

During dispatch, `_core_clock` re-runs the full original M3 evaluator on original
inputs with current evaluation clocks, including at `_AdmissionAdapter`'s final
validation after the PREPARED declaration. This rechecks missing/conflicting
sources, intervals, publication/correction coverage, acquisition ordering and
collection span, binding, fees, and all existing-contract checks. The original
`required_from`/`required_through`, source starts, covered intervals and publication
times are never rewritten to claim renewed evidence. An earlier consistent M3
report is not a substitute for this re-evaluation.

After that evaluator returns, a **new** UTC/monotonic sample checks the earliest
scalar deadlines, so time spent evaluating cannot extend them. M3 requires exact
elapsed UTC/nanosecond agreement with its original previous-clock watermark;
the wrapper's general sub-millisecond tolerance cannot override that requirement.
Final scope checks also reject changed plan, owner/epoch, policy or session.

If evidence/clock availability fails **after admitted emission**, the M4 adapter
records the canonical UNCERTAIN/POTENTIALLY_SENT outcome and retains reservations.
It does not persist a success-free DONE error with an attempted order and no
replayable result. Storage failures still fence and use existing interrupted
recovery; replay mismatches are never swallowed as live observation failures.

## M4-A02: validation, admission, commitment and emission

Actual ordering in this M4 profile is:

```text
outer one-time permit consumed
  -> START + PREPARED declaration committed (identity/key/reservations)
  -> inherited authorization checks under W/T/A/O
  -> fresh M3 evaluation + new UTC/monotonic deadline sample + readiness/owner checks
  -> DispatchControl.admit under G (local admission linearization)
  -> inherited FakeExecutionTransport._send / sent-list append (actual fake emission)
  -> optional BROKER observation commit -> DONE
```

The **final freshness validation point** is the new clock pair checked by
`_core_clock` during `_AdmissionAdapter._admit_handoff`. The **admission point** is
the accepted `DispatchControl.admit` state update under G. Stop's competing
linearization point is `DispatchControl.fence` under that **same G**. Both release
G before any SQLite, clock/evaluator callback, transport activity or writer-lock
wait. Dispatch lock order remains W -> T -> A -> O -> G. Stop releases G before
using the inherited priority latch and waiting for W. No additional racy Event
read is presented as shared arbitration.

This reuses the ordering rule in `PINNED_EXECUTION_INFRASTRUCTURE.md`:

| Ordering/window | Supported result |
| --- | --- |
| Stop before final validation or Stop wins G | No new fake emission; a completed definite pre-admission denial can use the existing NOT_SENT cancellation path |
| Admission wins G, then Stop before emission | At most one possible emission; never retrospectively NOT_SENT |
| Declaration persistence uncertain | No new admission/emission; retain canonical commitments and fence |
| Crash after G, before emission/outcome commitment | Declaration-only recovery remains POTENTIALLY_SENT, even when a test knows no append occurred |
| Evidence expires or response becomes unavailable after admitted emission | UNCERTAIN/POTENTIALLY_SENT; retain reservations, STOP and no retry |
| Completed Stop operation | Inherited durable Kill Switch completion; a volatile G fence alone is not a durable receipt |

Unlike HTTP-v2, M4 retains its existing **declaration-before-admission** commitment
order. It does not add HTTP-v2's second PREPARED decision barrier or claim to have
persisted an admission decision before emission. The G denial bit joins this new
profile's existing Stop trace and is committed with BROKER/DONE when available;
complete replay consumes it without invoking live G or fresh clocks. Interrupted
prefixes without a committed outcome keep the original conservative recovery.
The journal profile distinguishes this trace from all historical legacy traces.
No new economic ledger, reservation-release workflow, or real recovery authority
is introduced.

A stopped single-slot simulation cannot rearm. Consequently the control is
permanently fenced rather than implementing HTTP-v2's pending-ticket/rearm
lifecycle. `close` fences locally and closes the store; it does not promise a new
durable Stop receipt. Recovery still starts killed with old permits invalid.

The earlier documentation's "Stop before handoff blocks it" was too broad and is
superseded by the G-ordering contract above. The inherited Fake sent-list append
records actual simulated emission; it is **not** this new profile's admission
point. `FakeRequest.at` remains the inherited authorization sample, not independent
proof of physical emission time. Recorded clock traces carry final validation
samples. Neither sampling nor G is atomic with later emission: scheduler delay,
clock advancement or a Stop after valid admission can occur before the append.
There is no hard real-time, zero-width check/transmission guarantee, real-network
rollback, or SQLite/Broker network atomicity. This remains fake-only.

## BUY, SELL and the settlement boundary

One canonical journal admits one slot only. Tests use the proposed one-share
BUY / separately approved one-share SELL round solely as a fictional envelope.
A SELL requires original synthetic ownership evidence, owned shares in the
independent account baseline, resolved prior-BUY history claims and a new exact
SELL consent. A BUY approval or permit cannot authorize that SELL.

The SELL fixture uses a separately initialized canonical database with an
explicit synthetic ownership baseline. It does not inherit the BUY's fake fill,
release its reservations, or prove cross-database round uniqueness. Global
round/account fencing and a BUY-to-SELL transition backed by actual reconciled
balances are unsupported. The smallest future decision is an independently
accepted settlement/reservation reconciliation contract plus canonical round
ownership before allowing that transition. No such contract is introduced here.

With the one-share, whole-share envelope, a nonterminal partial fill is
mathematically impossible; it is quarantined. Valid multi-share partial results
are covered by the unchanged fake/durable regression tests. Fractional shares
are not enabled to manufacture a partial-fill success case.

## Persistence and recovery limits

No shared schema/codec or legacy-profile changes. New M4 journals use
`offline-supervised-slot-admission-v1` to distinguish their additional final
clock/Stop/admission observations. The old `offline-fake-execution-v1` profile
remains readable with its original adapter/replay rules; no historical bytes or
hashes are migrated or reinterpreted. This is an execution-journal discriminator,
not a new financial profile. The existing header durably commits the full plan
fingerprint. Existing order rows and journal commit exact intent/key,
reservations, approval digest and fake dispatch declarations. Original private
source bytes and plan documents must be retained by the operator separately for
an audit; their digest alone cannot reconstruct them or authenticate consent.
Missing retained originals block independent verification and never permit resume.

`SimulationRecovery` opens the same canonical binding through the existing
replay implementation. Historical reconstruction uses only a private playback
fake; the caller's fake receives no sends. Restart clears permits, increments
owner epoch, requires fresh state and leaves Kill Switch ON. The new recovery
surface offers only orders, results, reservations and close. It has no prepare,
approve, rearm, refresh-account or dispatch path, even for a crash before send.

A committed dispatch PREPARED marker without a trusted response is conservatively
potentially sent. A crash after commitment can therefore retain reservations
although the fixture recorded no send. A response committed before application
is validated by original recovery. SQLite commit and a future Broker network
action are **not atomic**. No claim of such atomicity is made for this simulation.
The cooperative canonical path/lease is not cross-host fencing or protection
against coherent rollback of an entire database and all operator pins. Copies,
restores and changing the canonical database require separate recovery design.

## Real Paper Execution Gap Matrix

| Area | Reusable offline component | Missing real evidence / decision | Required separate work and acceptance |
| --- | --- | --- | --- |
| Intent and risk | PreparedOrder, exact canonical hashing, Risk and Kill Switch | An accepted real financial policy and current authoritative inputs | Preserve vetoes; independently review real pre-send use |
| Identity and runtime | M2 raw-source/configuration consistency and pinned native parsing | Authenticated current Paper identity, process/session/connection continuity, external activity coverage | Design accepted authenticity/trust authority and revocation; test wrong/live identity, reconnect and stale callbacks |
| D2 | M3 scope/liability diagnostics | Formal completeness/publication/correction decision and authoritative all-obligation coverage | Explicit operator authorization and independent design acceptance; no zero-by-absence |
| D4 | M3 account/route/plan/category/all-fill diagnostics | Formal fee applicability/all-fill bound decision, delayed fees and corrections | Separate accepted fee contract; planning reserves are not proven bounds |
| Supervised policy | M1 exposure and content functions | ADR remains PROPOSED / NOT ACCEPTED | Separate financial decision and independent approval before any real execution profile |
| Execution authority | Volatile registry and per-order synthetic binding pattern | Authenticated operator consent and executable issuer trust design | New explicit authorization and independent security acceptance; no synthetic-to-real token conversion |
| Native transport | Pinned SDK schema/decoder and read-only evidence contracts | Actual IBKR order ID allocation, contract/order mapping and narrow outbound boundary | Separately authorize and test real transport. No placeOrder, cancelOrder, outbound order allowlist or activation switch added here |
| Pre-send boundary | Canonical journal/idempotency and final stop/expiry checks | Real pre-send authority revalidation, local durability ambiguity and remote-send semantics | Independent race/crash review; never assume local commit plus network send is atomic |
| Unknown response | Conservative fake STOP/reservation semantics | Authentic order/fill/fee correlation and complete Broker history | Explicit operator recovery; no automatic reconnect/replay/resubmit |
| Settlement / SELL | Native evidence quarantine and retained reservations | Module 5 fee/fill reconciliation, independently supported ownership and finalized obligations | Formal booking/release rules and independent testing before sequential BUY-to-SELL |
| Restart / fencing | Canonical lease/replay; future pinned-owner primitives | Module 6 real recovery, restore/clone defenses and account-wide owner continuity | Separate recovery authority, current Broker comparison and security acceptance |
| Permission and tests | Offline FakeSocket and OS-denial harness | Explicit per-order real Paper permission, sandbox limits and accepted test environment | Separate operator authorization and independent acceptance; zero Live or paid authority inferred |

## Verification and review

Run the focused integration suite with an explicitly supplied pinned SDK using
`tools/verify_ibkr_supervised_lifecycle.py --sdk-source <official-1052.1-source>`
under OS network/credential denial, isolated Python and disabled pytest plugin
autoload. It reuses existing fictional fixtures and the existing FakeSocket
native configuration decoder path. Ordinary pytest explicitly skips the native
integration precondition when this opt-in fixture is unavailable; a skip is not
recorded as a pass. Portable permit/transport rejection still runs normally.

Exact final focused and affected regression results, environment and reproduction
commands are recorded in `docs/PROGRESS.md`. The original independent audit is
preserved at `/private/tmp/alphaforge-m4-independent-audit/REPORT.md`; targeted
independent re-audit of this correction is pending. No
push, PR, merge, real Broker connection/order, paid service or spending is part
of this local implementation.

### Original reproductions and corrected-deadline tests

Original independent scripts are unchanged. Before correction they reported
43 passed / 6 failed: two HIGH stale-M3 sends and four MEDIUM Stop-before-admission
sends. After correction the four original Stop cases pass unchanged. The two
original HIGH scripts are rejected earlier, at approval: they request NOW+12
expiry while the corrected financial deadline is NOW+3. They also assert the
old, incorrect condition `actual_coverage_deadline < checks.expires_at`. Those
original scenarios cannot proceed unchanged under the corrected contract; their
post-fix pytest approval-stage failures are disclosed, not counted as passing tests.

`tests/test_ibkr_supervised_lifecycle_remediation.py` separately asserts that early
rejection, and tests the original D2/D4 waits with consent bounded to the actual
deadline. Its timing/Stop matrices preserve zero emissions for pre-admission
invalidity and retain possible-send semantics for failures after valid admission.
The original 85 Module 4 tests, original audit assertions and M3 evaluator remain
unchanged. No timeout is increased and no negative case is skipped.

### Final HIGH counterexample boundary coverage

The original two failures are **obsolete harness preconditions**, not passing
regressions: they expect NOW+12 consent to be accepted and assert
`actual_coverage_deadline < checks.expires_at`. The corrected source expiry and
advertised deadline are both NOW+3. `approve` therefore raises STALE at NOW+2,
before permit issuance, dispatch consumption or local admission, with zero Fake
emissions. Original files/logs remain unchanged, and their historical FAIL remains.

The separate `test_ibkr_supervised_lifecycle_high_boundary.py` directly exercises
the original vulnerable waits. It retains the original D2/D4 source times and
30-second age limit. Consent is bounded by the implementation's publicly reported
deadline and rehashed before issuance, using normal APIs: NOW+12 on rejected
`18f12f67bf032913cfd432f32b98857aa6fe56ba`, NOW+3 on corrected
`e35935f3b405a69ce3526e99448945122f0e9d0b`. This timing difference is deliberate
and disclosed; consent is never extended after issuance and evidence is never
refreshed. Both revisions successfully approve and reach the blocking boundary.

| Original case / replacement | Rejected source | Corrected source |
| --- | --- | --- |
| D2 liabilities, transport wait until NOW+4 | One Fake emission; zero-send assertion fails | Zero emissions, STALE/NOT_SENT; final original M3 evaluation observed |
| D4 fees, transport wait until NOW+4 | One Fake emission; zero-send assertion fails | Zero emissions, STALE/NOT_SENT; final original M3 evaluation observed |

The test observes, without replacing, the original M3 evaluator's result in the
actual dispatch thread after the wait. It asserts BLOCKED/STALE, verifies that
the final admission hook never successfully returns, and checks NOT_SENT,
zero emission, consumed-permit rejection and exact recovery. Main-thread raw M3
assessment alone cannot satisfy that dispatch-thread assertion. At the final-
admission seam, all earlier authorization checks already succeeded before the
clock changes, so an earlier cached consistency report cannot pass the test.

The complete 20-case matrix covers both D2 and D4:

| Scenario | Deterministic coverage / result on corrected source |
| --- | --- |
| A: covered-from expiry before final admission | NOW+4 at transport wait, after committed PREPARED, and immediately before final admission; zero successful admissions/emissions |
| B: exclusive expiry equality | Same three seams at NOW+3; zero successful admissions/emissions |
| C: approval still valid while M3 expired | Unreachable for an accepted approval and unchanged original evidence; original overlong consent rejects before any attempt; deadline-bounded consent succeeds |
| D: approval and M3 both expired | All 12 A/B cases explicitly assert both deadlines have elapsed; dispatch-thread M3 still runs and returns STALE |
| E: evidence valid at admission, expired before emission | Successful admission observed at NOW+2, coherent clocks advance to NOW+3 in the pre-emission hook; one possible send, UNCERTAIN/POTENTIALLY_SENT, full reservations and Kill Switch |
| F: Stop before admission | Stop latch completes before the admission hook resumes; zero emissions |
| G: Stop after admission, before emission | Stop arrives after a successful hook return; exactly one Fake emission, never NOT_SENT, full reservations |
| H: restart after possible/uncertain send | E/G reopen with exactly the recorded result and Kill Switch on; no transport replay or second emission; consumed permits cannot retry |

C is a contract proof, not a skipped case. Let A be accepted approval expiry, E
be the earliest applicable original evidence expiry and t the coherent dispatch
time. The unchanged `approve` check requires A <= E; evidence expiry requires
t >= E and live approval requires t < A. These cannot hold together. The tests
exercise rejection of A > E and successful approval at A = E without altering
source times, validity rules or permissions. The existing remediation matrix
continues to cover acquisition-derived, explicit-provenance and shorter-policy
cutoffs in addition to covered-from expiry; all source deadlines remain binding.

The final identical new test file, run against an exact rejected `src/` archive,
reports **18 failed / 2 passed**. All 12 pre-admission expiry cases reach the
zero-emission assertion and fail with one emitted request each; two overlong
approval cases fail because the old code accepts them; two post-admission expiry
cases incorrectly confirm the stale observation; two Stop-before-admission cases
emit. The two after-admission Stop cases already pass on rejected source.
Corrected source passes **all 20**, including each original replacement; the
complete affected selection passes **1,134**. No production change was needed.

This completes local adversarial coverage of the two original HIGH scenarios,
not independent security acceptance. The original audit remains FAIL for its
reviewed revision; independent Astra High targeted re-audit is outstanding.
Post-admission scheduling/clock advancement, trusted-Python instrumentation and
real-network non-atomicity limits remain as documented above. Full commands,
source provenance, log locations and actual results are recorded in PROGRESS.
