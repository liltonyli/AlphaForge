# Dashboard V0.2 local main integration (2026-11-24)

## Pinned provenance

- Repository: `https://github.com/liltonyli/AlphaForge.git`.
- Worktree: `/Users/tonyli/Desktop/AlphaForge/AlphaForge-dashboard-v0.2`.
- Branch: `feature/dashboard-v0.2-readonly-integration`; initially clean.
- Audited feature HEAD / merge first parent: `27174ead11d94f105dab83f016a1b0970ef54c40`.
- Original base / verified merge base: `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`.
- Fetched target main / merge second parent: `f49f53b8baff704a7cba732a1c14200580175ed7`.
- Fetch updated the stale tracking ref `6304758` to the target above. The target
  equals the previously observed `f49f53b` (zero additional commits).
- All full commit IDs resolved exactly; original base is an ancestor of both
  parents. No rebase, squash or replacement of audited commits occurred.

## Protected source reconciliation

Scope remains every Python file under `src/` and `tools/`, plus `pyproject.toml`
and `uv.lock`. Feature changes against the original base contain no protected
paths. Main inherited 53 changed paths overall; its protected delta is 14 additions,
7 modifications and zero deletions, giving 161 current protected files:

```text
A	src/alphaforge/ibkr/account_updates_diagnostics.py
A	src/alphaforge/ibkr/cash_diagnostics.py
A	src/alphaforge/ibkr/cash_readonly.py
M	src/alphaforge/ibkr/paper_buy.py
A	src/alphaforge/ibkr/paper_buy_diagnostics.py
M	src/alphaforge/ibkr/paper_buy_financial.py
A	src/alphaforge/ibkr/paper_buy_presend.py
A	src/alphaforge/ibkr/paper_buy_presend_evidence.py
M	src/alphaforge/ibkr/paper_buy_runtime.py
A	src/alphaforge/ibkr/paper_buy_successor.py
A	src/alphaforge/ibkr/paper_buy_workflow.py
A	src/alphaforge/ibkr/paper_functional_acceptance.py
A	src/alphaforge/ibkr/paper_local_recovery.py
M	src/alphaforge/ibkr/wire.py
A	tools/ibkr_cash_readonly_once.py
M	tools/ibkr_paper_buy_once.py
A	tools/ibkr_paper_buy_workflow.py
A	tools/verify_ibkr_account_updates.py
M	tools/verify_ibkr_bootstrap.py
A	tools/verify_ibkr_paper_workflow_process.py
M	tools/verify_ibkr_supervised_lifecycle.py
```

The only overlapping path was `docs/PROGRESS.md`. Git merge-tree and the actual
merge both reported this single content conflict. Main's entire progress document
was preserved verbatim; feature insertions around the shared original document
were retained without dropping prior records. No financial-core conflict occurred.

Before merging, the original guard passed all 147 historical files and its three
extracted pure digest checks. Historical `protected-before.json` and
`protected-after.json` remain byte-identical to the audited feature HEAD.
The updated guard separately verifies those historical hashes against Git blobs
at the original base and audited feature HEAD, and current working bytes and
Git/index deltas against the exact pinned target main. It rejects extra, missing,
modified and staged-only protected files and file mode changes. Eight explicitly
synthetic Git-repository tests exercise these boundaries.

No current-main hash manifest was generated to replace historical evidence.
Current expected bytes come directly from the immutable pinned main commit.
The guard no longer executes extracted financial-core functions: after integrating
new main sources, those function definitions must not inherit historical execution
trust. Historical compact/spaced inventory digest reproduction remains separate
from the current comparison. The current compact inventory SHA-256 is
`a1cee8fde7df8953f2c49648033ff26444f273e3bb1e536532872b13cafb8b7b`.
This is source correspondence, not deployment approval or execution authority.
A future target-main advance requires explicit reconciliation and a new pin.

## Actual local verification

Commands used the existing Python 3.12 environment and installed locked frontend
packages. No dependency/lock change, install, download or spending occurred.
`UV_CACHE_DIR=/private/tmp/alphaforge-dashboard-integration-uv` avoided writing to
the restricted default uv cache; Python commands used `uv run --offline --no-sync`.

| Check | Actual result |
| --- | --- |
| `python -m pytest dashboard/backend_tests -q` | 108 passed, 0 failed/skipped, 13 upstream deprecation warnings, 7.60s |
| Guard regression subset | 8 passed; included in the 108 above, not additive |
| `npm --offline --ignore-scripts test --prefix dashboard` | 25 passed, 0 failed/skipped/cancelled |
| `npm --offline --ignore-scripts run typecheck --prefix dashboard` | Production and test TypeScript checks passed |
| `npm --offline --ignore-scripts run build --prefix dashboard` | Vite 8.0.13 passed, 32 modules |
| `python dashboard/scripts/check_offline.py` | Passed: 56 locked packages, 17 TS/TSX sources, pinned same-origin GET client |
| `ruff check .` | Passed |
| `ruff format --check .` | Passed: 380 files |
| `python dashboard/scripts/check_protected.py` | Historical 147 and pinned-main 161 passed |
| `git diff --check` and `git diff --cached --check` | Passed |
| Full `src/`, `tools/`, `tests/`, Python manifest/lock diff against target main | Empty |
| Dashboard runtime sources and package files against audited feature HEAD | Empty |

The initial restricted backend run had 73 passes and 33 setup errors from denied
127.0.0.1 binds. A permitted loopback rerun passed 106 tests; after adding the final
two guard regressions, the complete final suite passed 108. These runs overlap.
Unit tests retain outbound socket denial; the separately identified HTTP tests
use synthetic fixtures and ephemeral loopback ports. This is not an OS-wide network
sandbox claim. No real Broker data, credentials, execution database or orders were
accessed. No frontend browser acceptance was repeated for this integration.

## Scope and delivery

Research remains UNAVAILABLE with an empty run list. Trading remains read-only;
no Broker access or execution authority was added. USD formatting and exact-value
disclosures remain byte-identical to the audited HEAD and their tests pass.
Integration-only edits are this record, `dashboard/README.md`, the protected guard,
its synthetic regression tests and `docs/PROGRESS.md`; all other merge additions
and modifications are inherited from main verbatim.

Local PR preparation: GO against the pinned main only. Full repository tests and
GitHub CI were not run here; full CI remains required after future PR creation.
No push, PR creation or GitHub merge was performed. Remote main may advance after
fetch; reverify and reconcile before publication if it does. Historical real IBKR
validation limits and AF-AUD-01 full Research exclusion remain unchanged.
The final merge SHA is reported externally after commit to avoid a self-reference.
