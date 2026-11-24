# V0.2 quote timestamp precision — 2026-11-24

Parent `32f43baaaf486e4dd353f563395afcc28a5f935b` reproduced the acceptance
failure in headless Chrome against a real loopback Dashboard and SHA-selected
synthetic account/quote inputs. At 30.000001 seconds the Portfolio page showed
the load error and hid the supplied NetLiquidation and MSFT holding. The parent
browser check recorded 0 passed, 1 failed, 0 skipped and 0 deselected.

The client validates the UTC calendar second, parses up to six fractional digits
as integer microseconds, and compares the earliest callback with the response's
read time. The supported suffixes are `Z` and `+00:00`. The browser clock checks
the outer read time at its native millisecond precision and ages the display after
the read. Neither step decides whether a backend freshness declaration is valid.

| Observed age (seconds) | Backend declaration | Validated frontend |
| --- | --- | --- |
| 29.999999 | RECENT | accepted |
| 30.000000 | RECENT | accepted |
| 30.000001 | STALE | accepted |
| 30.001000 | STALE | accepted |

| Final synthetic check | Passed | Failed | Skipped | Deselected |
| --- | ---: | ---: | ---: | ---: |
| Backend excluding separate loopback file | 67 | 0 | 0 | 0 |
| Loopback HTTP | 33 | 0 | 0 | 0 |
| Frontend including the Python-to-TypeScript contract test | 21 | 0 | 0 | 0 |
| Production frontend in headless Chrome | 6 | 0 | 0 | 0 |

**Re-review.** Run `npm test` and `npm run build` in `dashboard/` with the project
Python environment or Python 3.12+ available. The timestamp integration test
invokes the real Python dashboard adapter against a temporary synthetic snapshot,
checks the four rows above, then reverses each freshness label and adjusts its
reason codes. All four contradictions must fail. The syntax and chronology test
covers invalid dates, missing timestamps, future timestamps, unsupported offsets
and sub-millisecond ordering errors.

For browser re-review, serve the production build with an exported synthetic
snapshot containing a NetLiquidation and an MSFT holding. With the quote callback
at 11:59:50 UTC and server read time at 12:00:20.000001 UTC, Overview must retain
both equity and the historical quote, and Portfolio must show the supplied holding.
The browser run also confirmed the Health, Strategies and Trading pages. With
the same response falsely labeled RECENT, Portfolio showed the error and hid the
data. These checks cover the timestamp finding; full responsive, theme, keyboard
and refresh interaction acceptance remains separate.

TypeScript typechecks, Vite build, Ruff, Git whitespace and offline source guards
passed. An intermediate Ruff format check requested line wrapping in the new
fixture; the project-configured check passed after formatting. All 147 protected
files matched original feature base `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`.
Research remains unavailable, AF-AUD-01 remains open for full Research, and real
IBKR integration remains NOT VERIFIED.

# V0.2 reduced-scope verification — 2026-11-24

Parent: `3aa92d3401d5e13494b1cca100bab8fed5e0943a`. The tested server has
no research reader. Full Research acceptance remains open under AF-AUD-01.
The following are local implementation checks using synthetic data.

| Current check | Passed | Failed | Skipped | Deselected |
| --- | ---: | ---: | ---: | ---: |
| Dashboard backend excluding the separate loopback test file | 67 | 0 | 0 | 0 |
| Entire loopback HTTP test file | 33 | 0 | 0 | 0 |
| Frontend Node and React tests | 19 | 0 | 0 | 0 |

The backend runs together cover the full Dashboard test directory. The producer
fixture generated 13 upstream deprecation warnings. TypeScript production and test
typechecks, the Vite production build, Ruff lint and format checks, the offline
source/lock guard and the protected digest guard passed. Frontend tests and build
used the candidate files and existing installed dependencies in a temporary directory.

A separate Python audit-hook probe recorded file opens during each API adapter
call with an approved synthetic display snapshot. Research opened zero files.
Dashboard and health each opened only `snapshot.json` twice and reopened its
directory to check identity. The displayed synthetic holding and exact bid
matched their inputs. Repository regression tests additionally exercised a complete
synthetic publication and a modified publication with an updated artifact hash,
with file opens forbidden during the API calls.

All 147 protected files matched the original base
`025cbb534304ad25c1a4bd7c25b5a8b7da356d65` and the protected inventory.
Browser acceptance and real IBKR integration remain NOT VERIFIED. See the
[current audit handoff](docs/AUDIT_HANDOFF.md) for the independent review scope.

## Historical verification

## V0.2 local verification — 2026-11-19 (America/Los_Angeles)

This records actual local checks, not real Broker integration or collaborator acceptance.
The original V0.1 verification history is preserved verbatim in
[docs/V0.1_VERIFICATION.md](docs/V0.1_VERIFICATION.md); its historical acceptance does not
apply to V0.2.
Baseline: `025cbb534304ad25c1a4bd7c25b5a8b7da356d65` (fetch and independent ls-remote agreed).
Environment: Python 3.12.16, Node 24.22.3, committed `uv.lock` and npm lockfile.

| Check | Actual result |
| --- | --- |
| `uv sync --locked --group dev` | Passed, 41 installed packages; no lockfile change |
| `npm ci --offline --ignore-scripts --no-audit --no-fund --prefix dashboard` | Initial cache miss for pinned Vite; no code failure |
| `npm ci --offline=false --ignore-scripts --no-audit --no-fund --prefix dashboard` | Passed, 26 platform-applicable packages installed from the official registry |
| `.venv/bin/python -m pytest dashboard/backend_tests -q` | 102 passed, 97 upstream deprecation warnings; includes explicitly identified loopback HTTP integration |
| `npm test --prefix dashboard` | 19 passed, 0 failed |
| `npm run build --prefix dashboard` | TypeScript production/test checks and Vite production build passed |
| `python dashboard/scripts/check_offline.py` | Passed: 56 lock entries, 16 TS/TSX sources, hash-pinned same-origin GET client, CSP and CSS boundaries |
| `python dashboard/scripts/check_protected.py` | Passed: all 147 protected files exactly preserved; three existing digest functions checked |
| `ruff check .` | Passed |
| `ruff format --check .` | Passed, 333 Python files |
| Built frontend HTTP smoke | GET `/` returned 200; health returned READ_ONLY, unknown Broker, false execution, unavailable account/quote/research |
| Browser visual/interaction QA | **Blocked**: CUA returned “The browser access host is unavailable” |
| Remote CI | Not run: no push/PR authorized in this stage |
| Real-data smoke | Not performed: no per-source Owner release authorization |

Affected regression selection (no acquisition commands):

```sh
MPLBACKEND=Agg MPLCONFIGDIR=/private/tmp/alphaforge-v02-mpl \
PYTHONPATH=src UV_CACHE_DIR=/private/tmp/alphaforge-v02-uv-cache \
uv run --offline --no-sync pytest -q \
  tests/test_research.py tests/test_strategy_audit.py tests/test_strategies.py \
  tests/test_ibkr_account_positions.py tests/test_ibkr_live_quote_probe.py
```

Result: **187 passed, 64 skipped, 331 warnings**. The 64 existing account-position tests
require `verify_ibkr_account_positions.py` under OS network denial; that specialized
harness was not run. Skipped tests are not passes. Warnings concern upstream NumPy
`timedelta` deprecation in exchange_calendars. The full repository pytest suite was not run;
financial-core files are unchanged and the affected synthetic suites were selected.

A local environment issue prevented the freshly installed editable `.pth` from adding
`src` to `sys.path`; direct `uv run ... import alphaforge` initially failed. Affected core
regression commands explicitly used `PYTHONPATH=src`. The Dashboard test conftest explicitly
adds the repository root and `src` for the synthetic-producer compatibility test. The backend
itself needs only the standard library and imports no alphaforge code. No dependency pins
or protected project metadata were altered to work around the local issue.

Development history: the first 55 contract/filesystem tests passed. The first expanded run
hit the local import-path issue; after explicit test import setup, one architecture-guard
assertion needed the standard-library `collections` module added following Ruff's import
normalization. V0.1 tests that assumed zero API service states and treated a version number
as a monetary value were updated to the V0.2 contract. These earlier failures are not hidden
by the final passing results. A final self-review also found that a failed second snapshot
read could retain the validated first-read object; this was fixed by clearing it on every
read failure, with two explicit changing/disappearing-file regressions. Two more quote
checks cover unsupported/conflicting market-type and contract fields.

Coverage includes missing/invalid schemas, statuses and completion/cleanup flags;
Decimal precision, null/zero distinctions; future/expired quote times; inconsistent
bid/ask/acquisition identities; publication hashes/inventory and real synthetic producer
compatibility; symlinks, hard links, FIFOs, oversized files, directory swaps and changing
multi-file reads; Host/Origin/method/header/path rejection; redaction and fixed errors;
no core imports/outbound execution calls; protected digests; frontend malformed responses,
byte bounds, fixed GET routes, loading/error/stale/unknown rendering, themes and navigation.

React server-rendering and source assertions do **not** execute browser effects, keyboard
navigation or a mobile layout engine. The unavailable browser tool leaves real desktop/mobile
navigation, appearance switching, focus behavior, refresh lifecycle and visual layout as
explicit acceptance checks for the independent reviewer. No screenshot is claimed.

## 2026-11-23 — Targeted audit remediation verification

Parent/audited implementation: `eee6baca8e4be0e354c42c4ad132c31a7aaae596`.
The exact full SHA, branch, worktree, clean initial state and original-base ancestry
were checked before changes. The prior independent audit returned NO-GO; this section
records implementation verification only, not a replacement acceptance decision.
See [finding disposition and re-review handoff](docs/AUDIT_REMEDIATION.md).

No dependencies were changed or downloaded. The existing Python 3.12 environment and
installed frontend dependencies were reused. Python bytecode/pytest caches were disabled;
synthetic data and frontend test/build outputs were placed under `/private/tmp`. The
frontend was tested from a byte-identical copy of tracked source/manifests with the existing
node_modules copied into that temporary directory. Actual V0.2 source was used for the final
backend and affected regression runs. No other existing worktree or stash was modified.

| Check | Actual result |
| --- | --- |
| Four original audit reproductions against unchanged implementation | **4 failed as expected**, each `DID NOT RAISE Rejected` |
| Final targeted semantic-integrity suite | **63 passed**, 0 failed/skipped/deselected; 505 upstream warnings |
| Final complete Dashboard backend suite | **172 passed**, 0 failed/skipped/deselected; 601 upstream warnings |
| Existing frontend tests | **19 passed**, 0 failed/skipped |
| TypeScript production/test typechecks and production build | **PASS** |
| Affected Python regression selection below | **187 passed, 64 skipped, 0 deselected**, 331 upstream warnings |
| Offline frontend network/lock/source checks | **PASS** |
| Protected inventory and existing digest algorithms | **PASS**, 147 files unchanged |
| Ruff lint / format check and Git whitespace check | **PASS** |
| Browser-control availability retry | **Blocked**, `The browser access host is unavailable` |
| Browser interaction/mobile/refresh/disconnect acceptance | **NOT VERIFIED** |
| Remote CI and real-data integration | **NOT VERIFIED**, neither performed |

Commands (run from the V0.2 root unless noted):

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src MPLBACKEND=Agg \
MPLCONFIGDIR=/private/tmp/alphaforge-remediation-mpl \
.venv/bin/python -m pytest dashboard/backend_tests -q -p no:cacheprovider \
  --basetemp=/private/tmp/alphaforge-remediation-verified-backend --tb=short

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src MPLBACKEND=Agg \
MPLCONFIGDIR=/private/tmp/alphaforge-remediation-mpl \
.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_research.py tests/test_strategy_audit.py tests/test_strategies.py \
  tests/test_ibkr_account_positions.py tests/test_ibkr_live_quote_probe.py \
  --basetemp=/private/tmp/alphaforge-remediation-final-regression --tb=short

# In the temporary copy of dashboard/:
npm test
npm run build

# In the V0.2 worktree:
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python dashboard/scripts/check_protected.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python dashboard/scripts/check_offline.py
.venv/bin/ruff check --no-cache .
.venv/bin/ruff format --check --no-cache .
git diff --check
```

The semantic suite includes the four rehashed original attacks, malformed shapes for
every required JSON kind, provenance/schema/strategy/source conflicts, corresponding
metric and CSV conflicts, signal/order references, source/reason bounds, and optional
corporate artifacts. Twenty legitimate producer cases cover all four supported models
with normal, unfilled, absent-input, explicitly omitted, and corporate-action benchmarks.

Directory-race coverage includes a new directory, symlink, and disappearance. HTTP
coverage now includes an absolute deadline for trickled request lines/headers, subsequent
health responsiveness, joined watchdogs and oversized request-line recovery. The service
uses only one handler plus one watchdog; it does not claim availability under sustained
local flooding or preemption of stalled OS disk I/O.

Intermediate results are retained here: the initial non-HTTP/HTTP expanded runs passed
141 and 29 tests respectively; an early complete run passed 170 tests. After adding two
string-bound regressions, one full run reported **171 passed, 1 failed** because the new
slow-client test assumed EOF, whereas macOS returned `ConnectionResetError` after the
server correctly shut down the connection. The test now accepts EOF or TCP reset as
closure while retaining the health-response and elapsed-time assertions. Production
server behavior was not weakened. The final complete run above passed all 172 tests.

All 64 regression skips still originate from the missing `pinned_readback_sdk` fixture
in ordinary pytest, with reason `Requires verify_ibkr_account_positions.py under OS denial`.
The dedicated SDK/OS-denial harness was not invoked. These are not passes or real-Broker
acceptance. The existing Git provenance regression ran this time in its disposable synthetic
repository; it did not create a commit in another existing project worktree. Warnings
remain the exchange_calendars/NumPy timedelta deprecations.

Protected values before and after remediation (also matched to the original base bytes):

```text
file_count: 147
buy_probe_sha256: d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063
account_artifact_sha256: 0a3b5a56c7f279abfde444c0479c37410fa1ba8d80cd0e3d57999ee42a9387da
```

No frontend source was changed. No Broker, private account evidence, execution approval,
durable slot or execution database was accessed. No financial engine or protected source
was modified. Local remediation is ready for targeted independent re-review; browser
acceptance and real-data authorization remain separate, outstanding gates.
