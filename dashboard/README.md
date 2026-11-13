# AlphaForge Dashboard V0.1 — Stage 1B

Local React + TypeScript + Vite frontend foundation. The production UI defaults
to Simplified Chinese. This directory does not implement an API, financial
calculations, market-data ingestion, brokerage access or trading controls.

## Local preview

Prerequisites: Node.js >=22.13 and npm, with the locked packages already cached
for a fully offline installation. No dependency download is authorized by this
stage. `.npmrc` defaults to offline installation and disables audit/funding calls.

```sh
cd dashboard
npm ci --offline
npm run dev
```

Open `http://127.0.0.1:5173`. The server binds to loopback only. Hash navigation
supports `#/overview`, `#/health`, `#/portfolio` and `#/strategies`, including
browser back/forward and direct links without server-side route fallback.

```sh
npm run typecheck
npm test
npm run build
npm run preview
```

The production preview uses `http://127.0.0.1:4173`. If npm reports missing cached
packages, stop and report the offline blocker; do not remove the offline setting
or replace the locked dependencies without review. Build output is ignored.

## Architecture and components

- `src/App.tsx`: application shell, accessible sidebar disclosure, hash routing,
  navigation focus, document title and browser-local appearance preference.
- `src/model.ts`: page identifiers, explicit status codes, initial research scope.
  It contains no balances, prices, positions or performance observations.
- `src/preferences.ts`: typed theme parsing, system-theme resolution and optional
  browser storage. Only appearance is persisted, under
  `alphaforge.dashboard.theme`; storage failures fall back to in-memory settings.
- `src/locales/zh-CN.ts`: shared visible copy, page titles, descriptions, table
  headings, empty states, controls and accessibility labels. Brand name is
  localized; canonical ticker symbols remain unchanged. Internal status codes
  stay English and render Chinese labels.
- `src/styles/tokens.css`: centralized light/dark colors, spacing, radii, shadows,
  typography and motion duration. `app.css` provides responsive component styles,
  visible keyboard focus, reduced motion and forced-colors handling.
- `src/components`: `Icon`, `ThemePicker`, `Panel`, `MetricCard`, `StatusBadge`,
  `EmptyState`, `PageLink` and `BoundaryNote`.
- `src/pages`: `Overview`, `Health`, `Portfolio` and `Strategies`. No data layer,
  provider adapter, polling, API client, synthetic dataset or service worker.

Native radio controls support arrow-key appearance selection. Navigation uses
real links with `aria-current`; a skip link preserves the current route. Route
changes focus the page heading. At <=760px, navigation becomes an inline
disclosure: hidden controls leave the tab order, Escape closes the disclosure
and returns focus to its toggle. There is no modal or focus trap. Tables have
column/row headers, a caption, and a keyboard-focusable horizontal scroll region.

## Data and security boundaries

All missing data remains `UNKNOWN`, `UNAVAILABLE` or `NOT_CONNECTED`, translated
to Chinese for presentation. No zero placeholders, sample balances, charts,
returns, connected-account indicators or running-strategy indicators are used.
The five symbols describe research scope only. Health rows describe missing
connections, not live checks. Risk/execution state is unknown and never inferred
from frontend availability. Synthetic tests use an explicitly labeled storage
failure and are never imported into the production UI.

The UI makes no data requests and reads no credentials, repository datasets or
broker files. Dependencies and fonts are local; there are no analytics or remote
assets. CSP restricts resources to the same origin, disables objects/forms and
allows same-origin connections for Vite development HMR. CSP is defense in depth,
not an OS network sandbox; the source guards are not a runtime security audit.
No secrets belong in Vite environment variables or this directory. A future API
requires separate review. Research/backtest results must remain distinct from
actual account performance, with original currency and units preserved.

## Stage 1G frontend CI

The amended workflow adds a separate Ubuntu 24.04 / Node.js 24 LTS frontend job,
leaving Python Tests and Ruff unchanged. It uses official npm registry packages,
clean `npm ci --offline=false --ignore-scripts --no-audit --no-fund`, verifies both
manifest hashes are unchanged, then runs typecheck, tests, build and the offline
guard from `dashboard/`. npm lifecycle hooks remain disabled throughout the job.
External Actions are fixed to full commit SHAs; cache/auth configuration is not
added. See `VERIFICATION.md` for developer pin review and local checks.

Prior local frontend results and prior Python-only CI #87 are historical evidence;
CI #88 actually passed both jobs, including clean frontend installation, manifest
hash checks, typecheck, 10 tests, build and the offline guard. Detailed remote
evidence is in `VERIFICATION.md`; latest HEAD/run status is recorded on PR #51. This workflow amendment requires
targeted review before human merge and has no independent acceptance claim.

## Stage 1E verification and lock provenance (historical)

Stage 1E final verification is recorded in `VERIFICATION.md`, including the exact
27-file Git inventory and the attribution of all evidence. Developer-run final
regressions passed with installed local dependencies:

```sh
npm --ignore-scripts --offline run typecheck
npm --ignore-scripts --offline test
npm --ignore-scripts --offline run build
python3 scripts/check_offline.py
```

All 10 Node/React server-rendering tests passed. The offline guard checks lock
references/integrity fields, local imports and selected network/CSS boundaries;
it does not substitute for a runtime security audit. No package installation or
lifecycle hooks were executed during final verification.

The operator reported nine Chrome manual acceptance checks as PASS: 1440px,
768px, 320px/menu, three appearance modes, keyboard interaction, skip-link/Escape,
normal-path console/CSP, refresh/history and 200% zoom. This closes the manual
browser acceptance gap in AUD-01 locally; independent browser automation remains
NOT VERIFIED. The independent Astra High CONDITIONAL verdict is user-reported
and is not upgraded to an independently issued PASS by this verification.

AUD-02 remains an accepted nonblocking development limitation: the Vite error
overlay can conflict with strict CSP during development errors. CSP is preserved
without unsafe-inline/unsafe-eval. Normal application styles use same-origin HTML
stylesheet links; icons have intrinsic dimensions and CSS size ceilings.

The lockfile was derived offline from the locally installed Sites 1.1.6
`vinext-starter/package-lock.json`, retaining exact versions, registry URLs and
SHA-512 values for the selected dependency closure. A fresh `npm ci --offline`
installation was not rerun in final verification. Cross-browser coverage, full
accessibility conformance and dependency vulnerability assessment are not claimed.

Ready for Stage 1 frontend commit/PR review with these limitations disclosed.
No commit, push, PR, merge, deployment or Phase 2 approval is part of this delivery.
