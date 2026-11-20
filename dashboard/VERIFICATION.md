# V0.2 local verification — 2026-11-19 (America/Los_Angeles)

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
