# PaperCoordinator refresh/close contract remediation V1

Status: locally implemented; independent Astra High audit pending.
Base: `79e59dd1829e8fc4752aca71f6b56f539e63218e`, verified as latest remote
`main` through the GitHub read-only commit API before development.
Branch: `fix/paper-coordinator-refresh-close-v1`.
Worktree: `/private/tmp/alphaforge-paper-refresh-close-v1`.

Authorization is local implementation, fictional testing, documentation and a
local commit only. No PR #61/H1 source, execution permission, Risk Engine,
Contract A/B, idempotency, journal schema or recovery rule is changed.
**Paper Execution: NO-GO. Live Trading: NO-GO.**

## Defect and minimal correction

Previously, `PaperCoordinator._operation()` executed its action and then called
`inspect()` in separate per-core writer-lock (W) scopes. The refresh could commit
its `BROKER` evidence and `DONE` record and return ACCEPTED/BROKER_CONFIRMED;
close could then set `_closed=True`, `_ready=False` before inspection.
`recovery_required` would consequently turn the public result INDETERMINATE.
This conflated a completed operation's report with later closure. A subsequent
same-core query could likewise replace the result before the first report.

Only `PaperCoordinator.refresh()` now retains the existing reentrant W across
binding validation, `_operation(refresh)` and report construction, including the
existing error-report path. It reuses `inspect()` without overriding outcomes or
fabricating evidence. Other callers of `_operation()` remain unchanged.

Linearization and ordering:

1. A refresh's successful durable action is established by the existing `DONE`
   append returning under W. The corresponding report is constructed under that
   same uninterrupted W ownership, before returning/releasing W. No new journal
   transaction or broker acknowledgement is invented.
2. HTTP attachment admission closes at `_begin_close`'s ACTIVE-to-CLOSING change
   under the metadata lock M. This can happen during an already selected query;
   only that attachment's existing inflight slot may finish. It does not mean
   writer close has completed and does not authorize another request.
3. Actual writer close linearizes at `_closed/_ready` under W. Storage closure
   precedes attachment retirement. If close wins W first, refresh cannot return
   COMPLETED or issue another query. If an admitted query wins, writer close
   waits through its report snapshot. Closure failures retain existing ownership.
4. W remains per core. Existing W/transport T/adapter-gate order is unchanged;
   `_begin_close` releases M before waiting for W. No new transport-wide lock or
   global network serialization is added. Another attachment's close can finish
   while the first attachment's synthetic query is paused.
5. Kill/revoke/context/owner controls still request Stop before waiting for W.
   Do not apply the new lock to all of `_operation()`: that would defer these
   preemptive signals. A report may observe a pending Stop and still truthfully
   report retained query evidence; it never grants trading authority.

Reports are immutable historical operation snapshots, not current-session
permissions. A later standalone `inspect()` after close must still require
recovery. Unknown/missing responses remain UNCERTAIN/INDETERMINATE. A failed
`DONE` append remains ERROR with no certified result and full reservations.
Reopening can replay already durable evidence, but cannot retroactively certify
the failed live call, bypass the fresh-account gate, rearm or resubmit.

## Deterministic verification design

The original attachment test and its COMPLETED assertion are unchanged.
`tests/test_coordination_refresh_close.py` uses bounded Events and real RLock
contention, without sleep-based scheduling:

- A: pause at the action/report boundary; another thread tries W nonblocking.
  On Base, W is free and close completes before inspection, reproducing the
  defect for both concrete fake and synthetic HTTP cores. After the fix, that
  attempt observes W held, waits, and close follows the report.
- B/C: pause an inflight HTTP query, observe actual `_begin_close`, complete
  another attachment's close, and confirm own close remains pending.
- D: pause actual storage close while it holds W, start refresh, then release
  close; no new HTTP request is allowed. B covers the query-winning order.
- E: repeat pending close with authored timeout and 404/missing evidence, and
  with injected DONE persistence failure. Check conservative results, retained
  reservations, cleanup, reopen/replay and no additional SUBMIT.
- Independently test kill, revoke, owner fence and context Stop signals while W
  is held, and a second same-core query competing at the first report boundary.

The original auditor harness was found at
`/private/tmp/alphaforge-pr61-investigation/repeat.py`; an unchanged copy is kept
at `/private/tmp/alphaforge-refresh-close-verification/auditor_repeat.py`.
Its original close-first mode waits for close completion *inside core.refresh*.
That forced schedule reproduces Base, but after this fix it would intentionally
wait for an operation blocked by the very W it holds. It is not a valid post-fix
liveness test. The nonblocking W-probe regression above tests the same boundary
on both revisions without introducing that artificial dependency. Original
report-first, plain and stress modes remain valid and are reused unchanged.

## Reproduction environment

Python 3.12.16 and the committed `uv.lock`; `uv sync --locked --offline`
succeeded using the pre-existing default cache. An initial attempt with an empty
isolated cache failed because a cached matplotlib wheel was absent; no download
or spending was authorized or performed. Early reproduction used the main
worktree's existing Python; final regressions use the independent worktree's
newly synchronized environment and explicitly assert the loaded source path.

Every test process runs with `env -i`, macOS `sandbox-exec` denying `network*`
and credential roots/files, plus the existing fictional test fixtures. The
runner checks OS denial using a loopback bind and a fictional denied file,
then installs a Python socket audit denial and disables pytest plugin autoload.
No real credential is used as a probe. A 120-second process watchdog bounds
final pytest runs. The OS profile also denies `.codex`, `.env*`, `.aws`, `.ssh`,
GitHub credential config, Keychains, `.netrc`, `.git-credentials` and main data.
Subprocesses inherit OS restrictions. Profiles, synthetic databases and raw logs
remain outside Git in `/private/tmp/alphaforge-refresh-close-verification`.

Example invocation with those retained local artifacts:

```sh
sandbox-exec -f /private/tmp/alphaforge-refresh-close-verification/offline.sb \
  env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /private/tmp/alphaforge-paper-refresh-close-v1/.venv/bin/python -I \
  /private/tmp/alphaforge-refresh-close-verification/run_tests.py -q \
  tests/test_coordination_refresh_close.py \
  tests/test_transport_attachment_lifecycle.py
```

Actual counts and before/after observations are recorded in
[PROGRESS.md](PROGRESS.md). Stress is supplementary, not acceptance evidence by
itself. These tests establish only the exercised fictional schedules, not all
possible thread interleavings, cross-process atomicity or real broker safety.
Independent Astra High review remains pending; no collaborator acceptance is
inferred. Real execution and network acquisition remain outside this scope.
