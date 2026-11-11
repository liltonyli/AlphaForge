# Milestone 2: U5/U7 offline acceptance baseline

Date: 2026-11-10. Verdict: **Paper Execution NO-GO**.
Baseline and test results below describe the acceptance run on `main`; the later
documentation delivery uses `docs/milestone2-u5-u7-offline-acceptance`.

This is an independently rerun local acceptance baseline, not collaborator review,
investor approval, authentic Broker validation or real-account acceptance. U1
funding feasibility remains unresolved. No real Paper admission was implemented.

## A. Baseline, environment and actual verification

- Branch: `main`; HEAD: `3f812d7bcbc4d649ab1ff64a58d24393158a3a03`, exactly
  the requested baseline. Local `origin/main` matched; no fetch or remote-tip query.
- **Initial worktree was not clean.** `docs/PROGRESS.md` already contained an
  uncommitted Milestone 1 entry. It was preserved. Source, tests and lockfile had
  no initial tracked changes. This does not claim a clean-main verification.
- Existing `.venv`: Python 3.12.16; uv 0.13.7. Locked offline dry-run: 42 packages
  resolved, 41 checked, no changes. `uv pip check` found all installed packages
  compatible. No dependency installation or synchronization was performed.
- All 87 repository `src/alphaforge/**/*.py` files were compared byte-for-byte
  with the imported `.venv/lib/python3.12/site-packages/alphaforge` tree: no
  mismatches. Lock SHA-256:
  `5dd1dfa936880b38d380af35b14f1f7e7c5657b055c868ea1a78398bdfc6da57`.
- The first sandboxed `uv sync` dry-run exited 2 because the default uv cache
  could not create a lock temporary file. Approved offline reruns succeeded.
  That environment failure is separate from the pytest counts below.

Actual successful commands, from repository root:

```sh
uv --version
uv sync --locked --offline --dry-run
uv pip check --python .venv/bin/python
uv run --offline --no-sync python --version
uv run --offline --no-sync python -m pytest -q -p no:cacheprovider \
  tests/test_owner_session.py tests/test_owner_session_safety.py \
  tests/test_pinned_execution.py tests/test_local_inventory.py \
  --junitxml=/private/tmp/alphaforge-m2-u5.xml
uv run --offline --no-sync python -m pytest -q -p no:cacheprovider \
  tests/test_http_coordination.py tests/test_guarded_traces.py \
  tests/test_durable_execution.py tests/test_recovery_get.py \
  --junitxml=/private/tmp/alphaforge-m2-u7.xml
```

| Test file | Passed | Failed / errors / skipped |
| --- | ---: | --- |
| `tests/test_owner_session.py` | 101 | 0 / 0 / 0 |
| `tests/test_owner_session_safety.py` | 60 | 0 / 0 / 0 |
| `tests/test_pinned_execution.py` | 52 | 0 / 0 / 0 |
| `tests/test_local_inventory.py` | 93 | 0 / 0 / 0 |
| U5 selection | **306** | **0 / 0 / 0** |
| `tests/test_http_coordination.py` | 149 | 0 / 0 / 0 |
| `tests/test_guarded_traces.py` | 95 | 0 / 0 / 0 |
| `tests/test_durable_execution.py` | 119 | 0 / 0 / 0 |
| `tests/test_recovery_get.py` | 133 | 0 / 0 / 0 |
| U7 selection | **496** | **0 / 0 / 0** |
| Total | **802** | **0 / 0 / 0** |

U5 elapsed: 24.99s; U7: 25.25s; exit codes 0. Each invocation reported 3
exchange-calendars/NumPy timedelta deprecation warnings. Counts per file were
read from the actual JUnit testcase records, including parametrizations. Reports
are temporary local artifacts outside Git; reruns overwrite these report paths.
During documentation delivery, both existing reports were re-read without
rerunning pytest. Their suite totals and all eight per-file testcase counts match
the table and the prior executed-command outputs. Report SHA-256 values:

| Existing local report | SHA-256 |
| --- | --- |
| `/private/tmp/alphaforge-m2-u5.xml` | `5d25fe5811cb150c477a74be62f64ffebdc7b1b29aab950e2096fe3ec06c76f4` |
| `/private/tmp/alphaforge-m2-u7.xml` | `12680a27bc10894f47b8cb45eceea9a44f02df8d1c2bb840fa6c2a04ba989200` |

These hashes identify local reports, not authenticated test provenance. Actual
execution is recorded in the preceding session tool outputs; no CI run or
independent collaborator review is inferred.

The full repository suite and separate attachment/publication/security/thread
test files were not run. Importing their helper modules does not count as running
their tests. No Ruff result is claimed for this documentation-only milestone.

Existing autouse guards were left intact: Owner, safety, pinned, inventory and
trace tests reuse `test_http_coordination.offline`, which traps socket connection
APIs, HTTPS construction, credential loading, `_wire_exchange`, real
`PaperOrderHTTPTransport.exchange`, and `.env` opens. Recovery GET reuses
`test_order_http.offline` and adds SQLite/core-opening traps (the canonical
fixture test temporarily restores SQLite only to seed its disposable fixture).
Durable execution has its own socket/HTTPS/credential/`.env`-read guards and
requires exact fake transport types. HTTP integration also rejects non-fake
transports. Existing subprocess tests use authored temporary databases/fake
transports; in-process monkeypatches are not OS-level child-process isolation.
The production order transport remains unconditionally disabled, including GET
(`order_http.PaperOrderHTTPTransport.exchange`). No real GET/POST, credentials,
`.env`, real trading database, paid service, push, PR or merge was used.

## B. Acceptance matrices

Classification describes the stated offline behavior, not real Paper readiness:

- `VERIFIED_OFFLINE`: inspected assertions and this run establish the bounded
  synthetic invariant.
- `PARTIALLY_VERIFIED`: a relevant negative/retention or component invariant is
  established, but the full requested lifecycle behavior is incomplete.
- `NOT_IMPLEMENTED`: the requested integration has no implemented path here.
- `UNKNOWN`: actual external behavior/evidence was not established.

In references below, implementation modules are under
[`src/alphaforge/paper`](../src/alphaforge/paper/). Test aliases resolve to exact
files; function names in matrix cells are exact:

| Alias | Test file |
| --- | --- |
| OS | [test_owner_session.py](../tests/test_owner_session.py) |
| SS | [test_owner_session_safety.py](../tests/test_owner_session_safety.py) |
| PE | [test_pinned_execution.py](../tests/test_pinned_execution.py) |
| LI | [test_local_inventory.py](../tests/test_local_inventory.py) |
| HC | [test_http_coordination.py](../tests/test_http_coordination.py) |
| GT | [test_guarded_traces.py](../tests/test_guarded_traces.py) |
| DE | [test_durable_execution.py](../tests/test_durable_execution.py) |
| RG | [test_recovery_get.py](../tests/test_recovery_get.py) |

### U5: ownership, registration and inventory

| # / requirement | Classification | Implementation and passing assertion evidence | Boundary / missing integration |
| --- | --- | --- | --- |
| 1. Canonical DB identity and independent pins | VERIFIED_OFFLINE | `pinned_storage._PinnedAcquisition.read/accept`; `DurableExecutionCore.open_pinned`. PE `test_external_mismatches_never_promote_or_write`, `test_candidate_cannot_be_forged_and_pinned_read_does_not_refresh_expected`; LI `test_independently_pinned_identity_and_tip_required`, `test_stale_backup_same_inode_rejected_by_external_tip`. | Caller supplies trusted synthetic pins; the reader does not derive its own expected truth. Authentic bootstrap and durable external pin maintenance are absent. |
| 2. Exclusive writer lease | VERIFIED_OFFLINE | `_PinnedAcquisition.__init__`, `StateStore.acquire_pinned`, `OfflineOwnerSession.open`. PE `test_observer_releases_then_writer_owns_one_lease_continuously`; OS `test_independent_session_cannot_acquire_existing_writer_lease`; LI `test_other_process_lease_blocks_inspection`; SS `test_concurrent_initialization_claims_before_any_writer_mutation`. | Cooperative local ownership only; no account-wide Broker or cross-host fencing. |
| 3. Owner epoch and revision | VERIFIED_OFFLINE | `_PinnedAcquisition.read`, `StateStore.assert_revision`, `OfflineOwnerSession._context/_binding`. OS `test_scope_mutations_and_recomputed_digests_do_not_confirm`, `test_unexplained_state_changes_never_authorize`; LI `test_owner_restart_invalidates_old_anchor`. | Synthetic actual local state is checked; no common remote account revision is established. |
| 4. Registration freshness and revocation | PARTIALLY_VERIFIED | `inspect_local_inventory`, `_PinnedAcquisition._time`; `ControlledRecoveryGET.is_current/revoke`; `OfflineOwnerSession._context`. LI `test_expired_or_future_registration`, `test_collection_clock_rollback_or_excess_span`; RG `test_revocation_is_local_irreversible_and_non_authorizing`, `test_expired_or_revoked_inputs_do_not_publish`; HC `test_concurrent_stop_actions_before_handoff_prevent_http`. | Registration expiry, volatile owner/permit revocation and collector revocation are different things. No protected real registration/policy approval and revocation lifecycle exists. Collector revocation is local and non-durable. |
| 5. Local inventory consistency | VERIFIED_OFFLINE | `local_inventory._snapshot/_collect_local_inventory/inspect_local_inventory`, `storage.validate_rows`, core semantic replay. LI `test_empty_each_profile_repeated_read_is_nonmutating`, `test_lifecycle_history_uses_existing_reservations`, `test_rehashed_journal_and_checkpoint_still_require_semantic_replay`, `test_multiple_orders_sum_existing_reservations_once`. | Supported local profiles only; nonempty/uncertain inventory blocks. `test_local_evidence_enters_existing_readiness_without_authorizing` explicitly rejects mixed imported/synthetic readiness. No real admission bridge. |
| 6. No stale permit adoption after restart | VERIFIED_OFFLINE | `OfflineOwnerSession.open/run_once`, volatile `_PermitRegistry`; `DurableExecutionCore._invoke` restart. OS `test_volatile_capabilities_are_lost_across_restart`, `test_crashes_never_restore_outer_permits`; PE `test_new_incarnation_is_killed_and_old_permit_is_invalid`; DE `test_restart_ids_reservations_old_permit_and_freshness`. | Reopening creates a new owner and loses old authority; no positive real-owner permit path is implemented. |
| 7. Kill Switch ON after recovery | VERIFIED_OFFLINE | `DurableExecutionCore.open_pinned/_invoke`, `OfflineOwnerSession.open`. GT `test_valid_prefix_recovery_is_repeatable_and_uses_no_caller_transport`; HC `test_complete_workflow_is_durable_but_never_authorizes_network`; OS `test_volatile_capabilities_are_lost_across_restart`. | Tested restart returns killed; no automatic rearm. Stop does not cancel an already-open order. |
| 8. Owner handoff preserves reservations | PARTIALLY_VERIFIED | `DurableExecutionCore._snapshot/_load_history/open_pinned`; `OfflineOwnerSession.open`. DE `test_restart_ids_reservations_old_permit_and_freshness`; LI `test_prepared_order_and_accepted_order_keep_cash_and_fees`, `test_uncertainty_and_restart_do_not_resubmit_or_release`, `test_after_lease_release_new_owner_invalidates_prior_snapshot`. | Restart retains cash/fee reservations, and a new owner invalidates an old snapshot. This does not establish a real inventory-to-execution admission handoff. Session initial validation requires empty inventory and has no coordinator-adoption API. |
| 9. Rollback, replacement and owner conflict rejection | VERIFIED_OFFLINE | `_PinnedAcquisition._verify/read/accept`; `StateStore._check_path/assert_revision/append`. PE `test_replacement_under_lease_is_rejected`, `test_original_gap_modification_is_rejected_without_refresh`; LI `test_stale_backup_same_inode_rejected_by_external_tip`; DE `test_sql_transaction_rollback_blocks_owner_and_preserves_committed_reservation`; HC `test_copied_database_and_second_owner_are_blocked`. | Rejects the exercised synthetic attacks with independently retained pins. A simultaneously rolled-back external source of truth or another Broker client is outside this proof. |

U5 real operating integration is **NOT_IMPLEMENTED**; real external identity,
registration provenance and Broker exclusivity are **UNKNOWN**. Passing local
mechanisms do not close ADR U5.

### U7: dispatch, financial evidence and recovery

| # / requirement | Classification | Implementation and passing assertion evidence | Boundary / missing integration |
| --- | --- | --- | --- |
| 1. Durable PREPARED / BROKER / DONE | VERIFIED_OFFLINE | `DurableExecutionCore._operate/_barrier/_replay/_apply_interrupted`; `_JournalAdapter._observe`. HC `test_dispatch_crash_windows`, `test_acceptance_crash_windows`; DE `test_crash_dispatch_boundaries`, `test_crash_acceptance_boundaries`; GT `test_incomplete_prefix_trace_matrix`, `test_done_trace_consumption_for_every_command`. | Command-dependent marker sequences and interrupted prefixes are verified. DONE is a durable command outcome, not financial settlement. |
| 2. Exactly one Fake HTTP submission | VERIFIED_OFFLINE | `OfflineOwnerSession.run_once`, `FakeExecutionAdapter.dispatch`, `FakePaperHTTP._send`, guarded admission. OS `test_complete_synthetic_session_reuses_one_core`, `test_simultaneous_runs_consume_once`; HC `test_duplicate_dispatch_concurrency_keeps_one_http_post`. | At most one authorized fake attempt; successful fixture has exactly one fake POST. No exactly-once remote execution claim. |
| 3. Unknown responses | VERIFIED_OFFLINE | `_HTTPAdapter._apply_response`, `_HTTPCore._project/_retain_exchange`, `FakeExecutionAdapter._unknown`. HC `test_failure_then_404_never_proves_order_not_sent`, `test_malformed_broker_commit_survives_repeated_restart`; OS `test_uncertainty_is_durable_without_outer_permits`. | Timeout/malformed/missing or contradictory evidence preserves uncertainty, reservations and Stop; a 404 cannot prove NOT_SENT. |
| 4. No blind uncertain retry | VERIFIED_OFFLINE | `FakeExecutionAdapter.dispatch/refresh`, durable restart/replay. HC `test_failure_then_404_never_proves_order_not_sent`, `test_valid_followup_after_handling_timeout_does_not_retry_or_rearm`; DE `test_unknown_handoff_without_surviving_broker_evidence_never_queries_or_resends`; RG `test_http_failure_semantics_never_authorize_resend`. | Explicit fake lookups can add observations; they never issue a fresh POST or recreate consent. |
| 5. Partial-fill accounting | PARTIALLY_VERIFIED | `FakeExecutionAdapter._observe`, `_HTTPCore._project`, `_HTTPAdapter._apply_response`. DE `test_observations_replayed_without_booking_or_releasing_money`; HC `test_partial_and_terminal_evidence_never_imports_balances_or_releases`, `test_valid_mixed_partial_and_terminal_progressions_keep_full_reservations`. | Quantity/progression retained; full reservations remain. No HTTP partial execution booking to cash/shares. |
| 6. Final fill / exact execution amounts | PARTIALLY_VERIFIED | Same projection/observation path. HC `test_distinct_increasing_fills_retain_exact_average_without_inventing_amounts`; DE `test_valid_partial_cancel_duplicate_and_distinct_prices_across_restart`. | HTTP keeps exact Decimal averages but projected filled notional/fees are None for fills. Lower-level explicitly authored exact notional survives restart; it does not establish actual execution mapping or settlement. |
| 7. Fees / financial consistency | PARTIALLY_VERIFIED | `FakeExecutionAdapter._observe` checks fee budget, cumulative monotonicity and delta notional bounds; `_HTTPCore._project` supplies no HTTP fee evidence. DE `test_contradictory_history_remains_quarantined` (including fee), `test_valid_partial_cancel_duplicate_and_distinct_prices_across_restart`; HC exact-average test above asserts all projected fees are None. | No authentic execution/fee linkage, full financial reconciliation or positive financial completion in this integration. No zero-fee inference. |
| 8. Cancel / expire / reject | PARTIALLY_VERIFIED | `_HTTPAdapter._apply_response`, `ControlledRecoveryGET.collect`. HC `test_partial_and_terminal_evidence_never_imports_balances_or_releases` covers pending_cancel/canceled; RG `test_terminal_and_partial_facts_remain_unverified_only` includes canceled/expired/rejected. | Parsed states are observations only; no positive cancel/expire/reject accounting/release lifecycle. Standalone GET does not mutate the canonical DB. No actual cancel request was made. |
| 9. Duplicate execution / fee events | PARTIALLY_VERIFIED | `FakeExecutionAdapter._observe` event identity/deduplication and cumulative checks. DE `test_valid_partial_cancel_duplicate_and_distinct_prices_across_restart` asserts duplicate is a no-op with four retained observations; `test_contradictory_history_remains_quarantined`. HC `test_zero_average_variants_and_duplicate_consistent_queries_are_valid`. | Duplicate synthetic observations are covered. Repeated HTTP observations may have separate retained receipts. Independent execution-ID/fee-event deduplication, corrections and durable booking are not implemented in this HTTP path. |
| 10. Correct cash/shares/reservations after verified terminal events | NOT_IMPLEMENTED | Current negative evidence: HC `test_partial_and_terminal_evidence_never_imports_balances_or_releases`; DE `test_observations_replayed_without_booking_or_releasing_money`; LI `test_lifecycle_history_uses_existing_reservations`. | These assert retention, not correct post-trade balances or justified release. Separate `core.OfflinePaperCore._receive` / `durable.DurablePaperCore.receive` mock accounting is reusable, but is not connected to this HTTP Owner path and its tests were not rerun here. |
| 11. Crash/restart recovery | VERIFIED_OFFLINE | `DurableExecutionCore._replay/_apply_interrupted/_recover_interrupted/open_pinned`. HC `test_real_process_exit_never_resends_or_restores_permit`, `test_process_exit_after_failed_handling_broker_commit`; DE `test_real_process_exit_recovers_without_resubmitting`, `test_real_process_exit_rolls_back_incomplete_sql_transaction`; SS `test_io_failure_at_dispatch_barriers_keeps_canonical_recovery`. | Actual subprocess exits and injected persistence faults exercise synthetic durable recovery. Genuine Broker lookup-to-accounting recovery remains unimplemented. |
| 12. Repeat recovery without new POST | VERIFIED_OFFLINE | Same replay path uses private playback transport. HC `test_complete_workflow_is_durable_but_never_authorizes_network` checks three restarts and one original fake HTTP request; GT `test_valid_prefix_recovery_is_repeatable_and_uses_no_caller_transport` checks unchanged request history over three pinned reopens. RG `test_canonical_fixture_state_and_reservations_stay_byte_identical` traps submit and checks unchanged DB/state. | Replay is not a live query. Standalone recovery GET is non-durable, non-authorizing and not evidence that durable financial recovery completed. |

Real U7 Owner admission, wire handoff, financial accounting and durable real
recovery are **NOT_IMPLEMENTED** as an integrated path. Actual Broker behavior,
fee evidence and financial closure are **UNKNOWN**. These are distinct from the
offline rejection/recovery invariants above.

### Exact `_HTTPAdapter._apply_response()` behavior

See [http_coordination.py](../src/alphaforge/paper/http_coordination.py),
`_HTTPAdapter._apply_response` (baseline lines 856-883), `_HTTPCore._project`
(952 onward), and [fake_execution.py](../src/alphaforge/paper/fake_execution.py),
`FakeExecutionAdapter._unknown/_observe`.

Missing projections map to MALFORMED/UNSUPPORTED/UNCERTAIN according to retained
evidence, failure stage and handoff knowledge. Otherwise inherited observation
validation runs first. If no existing hard quarantine exists and there is any
filled quantity, or lifecycle CANCELED/EXPIRED/REJECTED, it returns
`_unknown(..., UNCERTAIN)`. This preserves reservations and financial uncertainty.
The projection deliberately does not derive execution notional or fees from an
average. Even zero-fill terminal status alone is insufficient for release.

Financial uncertainty is not always a hard protocol quarantine:
`test_distinct_increasing_fills_retain_exact_average_without_inventing_amounts`
explicitly asserts `entry.quarantine is None` while Kill Switch/recovery remain
ON and transmission remains uncertain. Invalid/contradictory facts can instead
create a hard quarantine. Neither mechanism was removed or weakened. No positive
test was obtained by manufacturing execution or fee evidence.

## C. Highest lifecycle independently verified

The integrated Owner path reaches one synthetic confirmed, acknowledged-open
order (`CONSUMED`, native report `COMPLETED`, `BROKER_CONFIRMED`, lifecycle
`OPEN_ACKNOWLEDGED`), followed by durable killed/recovery-only reopen with retained
cash USD 200 and fee USD 1 reservations and rejected old authority. Reports remain
`trading_authorized=false`. The OS complete test and HC complete/repeated-restart
test establish these bounded stages; they do not prove one Owner Session can
resume a real financial lifecycle.

Lower-level fixtures additionally reach retained partial/filled/canceled
observations with exact authored cumulative amounts. That is a different level
of evidence. **No financially verified filled-and-settled HTTP Owner lifecycle,
cash/share booking, terminal release, or real Paper admission was established.**
`OBSERVED_UNVERIFIED` from ControlledRecoveryGET is an observation, not a higher
durable recovery state.

## D/E. Remaining gaps and smallest coherent future changes

No production defect requiring correction was identified within this reviewed
offline scope. The 802 passing tests do not establish general correctness. Keep existing
offline contracts and guards. The bounded future integration surface, only after
the prerequisites and Stage 2 approval, is:

1. **U5 operating lifecycle:** establish canonical registration/bootstrap and an
   independently retained current pin lifecycle; bind protected policy approval,
   version/expiry/revocation. Consume current inventory under the same pinned
   writer owner, rechecking epoch/revision/checkpoint and preserving reservations.
   Reuse inventory, pinned acquisition, StateStore and Owner gates. Do not adopt
   a stale observer snapshot or add a second writer/ledger/service.
2. **Admission boundary:** build the separately approved real-Paper-only funding
   and readiness/Owner integration. Preserve A/B and the existing SYNTHETIC-only
   Session. Authentic acquisition, fee policy, local policy and currentness must
   precede permit issuance. This depends on defensible U1 evidence and U2-U6;
   synthetic balances cannot bridge it.
3. **U7 financial completion:** map independently justified execution and fee facts
   to the existing canonical accounting/validation path with exact amounts,
   stable execution/fee identities, duplicate/conflict rejection and durable
   application. Verify partial/final/terminal cash, shares and reservation
   consistency before release. An average or status alone is insufficient.
   Define the evidence semantics first; do not simply remove the current guard.
4. **Durable recovery and scoped wire handoff:** connect authentic bound lookup
   evidence to the existing durable journal/reconciliation under the same owner;
   preserve uncertain reservations and prevent resend. Reuse existing guarded
   Stop arbitration, transport stack and replay versioning. Do not activate a
   public enable switch or repurpose standalone ControlledRecoveryGET as durable
   authority. Only genuinely new persisted semantics would need a reviewed replay
   version; no change to historical replay is proposed here.

These are reviewable integration slices, not authority to implement them now.
No new infrastructure, risk engine, database, dependency or PR is recommended.

## F. Work that can be prepared before U1 resolves

Existing offline tests can continue to run unchanged. Acceptance specifications
and explicitly synthetic fixture designs can be prepared for:

- Registration bootstrap/pin update, expired/revoked policy, current owner scope,
  rollback/replacement/conflicts, handoff races and retained reservations.
- Missing liability/fee coverage, false zero inference, cross-account/database
  replay, stale inventory and mismatched policy denial; no positive U1 claim.
- Partial and final executions with exact supplied amounts/fees, duplicate and
  contradictory IDs, out-of-order/corrected facts, fee-budget overruns and bounded
  Decimal arithmetic. Expected cash/share/reservation effects must be explicit.
- Zero-fill and partially filled cancel/expire/reject, delayed/missing fees,
  terminal status without financial evidence and no premature reservation release.
- Crash before/after every execution/fee/journal application boundary; restart
  invalidates permits, preserves Stop, does not double-book and creates no new
  POST. Repeated recovery must be idempotent with respect to financial effects.

For the missing real admission and financial completion integrations, existing
APIs support negative/retention checks, not positive acceptance of those missing
paths. Existing synthetic acknowledged-open success remains covered. Positive
real admission/financial booking cases should remain specifications until the required isolated
interfaces exist; do not report them as passing, insert fake production evidence,
or weaken assertions. This milestone adds no tests or acceptance harness.
This plan has not received independent collaborator acceptance; ADR Stage 2
requires that acceptance separately.

## G. Approval and external blockers

The [funding ADR](ADR_PAPER_EXECUTION_BUDGET_V1.md) defines three stages, distinct
from the repository's Phase 1/Phase 2 restriction:

| Activity | Required boundary |
| --- | --- |
| Existing synthetic reruns, code inspection, acceptance/test specifications and public evidence review | Offline preparation only; no execution or funding approval inferred. This milestone performed no external research. |
| Resolve U1 authoritative exhaustive gross liability source, applicability, corrections/delay/cutoff; review other pre-implementation U2-U6 assumptions | Stage 1 feasibility evidence and independent acceptance. U1 remains unresolved; current implementation authorization stays NO. |
| Implement registration/policy/pin lifecycle, real admission, execution/fee mapping, durable real recovery or scoped wire integration | Explicit bounded Stage 2 implementation approval after Stage 1 prerequisites and independently accepted U5/U7 plans; separate repository phase approval where applicable. No code authorization is inferred from this milestone. |
| Actual account/credential/API GET compatibility checks | Separate explicit GET/credential authorization, even if read-only; Stage 2 approval does not grant it. None was performed. |
| Real Paper POST/order attempt and release | Stage 3: all applicable U1-U7 runtime/financial/recovery evidence and genuine Broker compatibility independently verified, plus separate explicit authorization for the specific order/release. Passing offline tests or Stage 2 approval is insufficient. |

No spending was authorized or incurred. USD 2,000 research capital remains
separate from the USD 300 development ceiling. Paper Execution remains **NO-GO**.

## Documentation delivery verification

Only this acceptance document and `docs/PROGRESS.md` are included in the delivery.
The existing Milestone 1 progress section is preserved byte-for-byte (6,872 bytes;
SHA-256 `e849fe3062c096f68aa0911aadc11530a2b16f7adebd0a3ef0591e3af136f738`).
Documentation checks cover relative links, Markdown fences/table structure, exact
test-function references, JUnit totals and per-file counts, unchanged source/tests/
lockfile, preserved prior progress, and `git diff --check`. There is no configured
Markdown linter in the repository; no new dependency was installed. No unchanged
test suite was rerun for delivery. This documentation commit grants no funding,
implementation, execution, release or spending authorization; no push or PR is
part of this delivery.
