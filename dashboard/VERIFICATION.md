# Stage 1G frontend CI amendment — 2026-11-12

## Verification scope and evidence separation

This amendment adds a separate `Frontend verification` job to
`.github/workflows/ci.yml` on Ubuntu 24.04 with Node.js 24 LTS. The existing
`Tests and Ruff` job, triggers, permissions and concurrency remain unchanged.
Only this workflow, Dashboard README/verification and `docs/PROGRESS.md` change.
Application source, CSP, package manifests and trading/safety modules do not.

Baseline checks: clean dedicated Dashboard worktree on `feature/dashboard-v0.1`;
local/remote/PR #51 HEAD `b22a6363ef8a86ec6bdc5ea6bb570e2caf78a427`;
remote main `426ecc34078d5e10a34bfa29e82ace40cfea15db`.

The previous GitHub CI #87 succeeded with Python tests/Ruff only; it did not
validate frontend installation or execution. Previous frontend passes were local
Node/React checks, distinct from operator Chrome manual acceptance and the
historical independent Astra High CONDITIONAL audit.

The new job performs a clean install with the exact command:
`npm ci --offline=false --ignore-scripts --no-audit --no-fund`, then runs
`npm run typecheck`, `npm test`, `npm run build`, and
`python3 scripts/check_offline.py`, all from `dashboard/`. SHA-256 comparison of
`package.json` and `package-lock.json` runs after installation (including when
installation fails after the initial hashes were recorded). Lifecycle hooks stay
disabled via the job's npm configuration, including for nested npm scripts.
Only the install overrides offline mode. The registry is explicitly
`https://registry.npmjs.org/`; all locked tarball URLs were checked against it.
No cache restore, registry authentication configuration or broker credentials
are supplied. Network configuration limits intended use, not OS socket access.

## Action pins and local developer review

- Checkout reuses the existing immutable
  `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1), with
  `persist-credentials: false`.
- Node setup uses the official v6.4.0 tag's immutable SHA
  `actions/setup-node@48b55a011bda9f5d6aeb4c2d9c7362e8dae4041e`.
  Developer review inspected the official action metadata and `src/main.ts` at
  that SHA: Node 24 runtime, explicit Node version input, optional registry-auth
  path unused, automatic package-manager caching disabled. This is a bounded
  developer configuration/source review, not an independent security certification
  of the full action bundle or its dependencies.

Actual local checks before commit:

- Ruby standard-library YAML parse: PASS; parsed original Python job and all
  top-level workflow settings compare equal. Original workflow text is preserved
  as a byte-identical prefix, with only the new job appended.
- Inspected package scripts, configs, guard and lock registry locations: PASS;
  no unexpected lifecycle hooks, credential reads or brokerage commands.
- Typecheck, 10 tests (0 failures/skips), production build and offline source
  boundary guard: PASS using existing local dependencies with hooks disabled.
- No local clean install was claimed or needed; clean installation is tested by
  the new GitHub job. No new package or local dependency download was introduced.
- Whitespace/scope and staged diff are checked before commit. `actionlint` is not
  installed locally; no actionlint pass is claimed.

## Remote evidence and required review

Actual GitHub evidence now supersedes the pre-push snapshot below:
[CI #88](https://github.com/liltonyli/AlphaForge/actions/runs/43361893063)
completed SUCCESS for workflow commit
`d33e6ecf5999d251c0d2f8cb495eae4be8116878`, tested as temporary PR merge
`dfe9014c968cb320f6eef272c3a602cd038778dd` against the unchanged base.

| GitHub job / check | Actual result |
| --- | --- |
| Frontend verification | SUCCESS |
| Ubuntu / Node / npm | Ubuntu 24.04 / v24.22.2 / 11.19.1 |
| Clean locked install with scripts/audit/funding disabled | PASS; 25 packages installed |
| package.json and package-lock.json SHA-256 checks | Both OK; unchanged |
| Frontend typecheck | PASS |
| Frontend tests | 10 passed, 0 failed |
| Frontend production build | PASS |
| Offline source boundary guard | PASS |
| Tests and Ruff | SUCCESS |
| Ruff lint / formatting | PASS / PASS (216 files) |
| Python offline tests | 5489 passed, 2528 warnings; 317.87 seconds |

These results were read from job status and logs, not inferred from local tests.
This documentation-only follow-up leaves workflow/application bytes unchanged;
its refreshed PR HEAD and repeat run are verified separately in the PR delivery
record. The new job closes frontend install/typecheck/test/build CI coverage, not
independent browser automation or independent workflow acceptance. Targeted review
of the amended workflow remains required before human merge.


At this pre-push documentation snapshot, the amended GitHub job has not yet run;
its success is not inferred from local checks. Actual refreshed PR HEAD, workflow
run link, both job conclusions, install/hash checks and frontend steps will be
recorded in [PR #51](https://github.com/liltonyli/AlphaForge/pull/51) after execution.
The authoritative run evidence is its GitHub Actions logs, not the earlier CI #87.
A failed clean install/check must be reported without CSP relaxation, lifecycle
script enablement, lockfile rewriting or speculative security workarounds.

Targeted review of the amended workflow is REQUIRED before human merge. No
independent acceptance of this amendment is claimed. AUD-01's operator manual
acceptance and independent-browser-automation NOT VERIFIED status remain distinct;
AUD-02's nonblocking development-overlay limitation and strict CSP remain intact.
No merge, auto-merge, new PR, trading feature or Phase 2 approval is included.

---

# Stage 1E final verification — 2026-11-12

## Evidence ownership and finding disposition

The user supplied the independent Astra High audit summary: CONDITIONAL, with
AUD-01 MEDIUM (insufficient real-browser evidence) and AUD-02 LOW (Vite error
overlay / strict CSP compatibility). This final verification did not rerun that
independent audit or inspect an original signed report. The historical independent
CONDITIONAL verdict is not relabeled as an auditor-issued PASS.

The operator reported the following Chrome manual checks as PASS in the Stage 1E
request. These are operator-provided observations, not developer-reproduced or
independently automated results; no screenshots, console exports, browser version,
OS details or test execution timestamps were supplied or invented.

| Operator manual check | Reported result |
| --- | --- |
| Desktop 1440px layout and navigation across all four pages | PASS |
| Tablet 768px layout without overflow | PASS |
| Mobile 320px layout, menu open/close | PASS |
| Light, Dark and System appearance modes | PASS |
| Keyboard Tab navigation and theme/menu interaction | PASS |
| Skip-link focus visibility and Escape behavior | PASS |
| No observed unhandled console errors or application-blocking CSP violations | PASS |
| Refresh and browser Back/Forward navigation | PASS |
| 200% browser zoom without severe clipping | PASS |

**AUD-01 local disposition:** CLOSED for the manual browser acceptance gap,
using the operator's nine explicit observations as the evidence. Independent
browser automation remains **NOT VERIFIED**. This closure does not establish
complete accessibility conformance, automated viewport coverage or independent
auditor sign-off. Reduced motion, forced colors and denied storage are outside
this nine-check manual evidence set; source/unit coverage is not manual proof.

**AUD-02 local disposition:** ACCEPTED NONBLOCKING DEVELOPMENT LIMITATION.
Strict CSP is unchanged: no `unsafe-inline` or `unsafe-eval`. The Vite development
error overlay may use style mechanisms incompatible with the policy when a dev
error occurs. The operator's normal-path console PASS does not test error-overlay
rendering. Application styles load through same-origin links; production output
has no Vite development overlay. No overlay workaround, new dependency or policy
relaxation was introduced.

## Workspace and developer-run final regressions

- Remote: `https://github.com/liltonyli/AlphaForge.git`.
- Worktree: `/Users/tonyli/Desktop/AlphaForge/AlphaForge-dashboard-v0.1`.
- Branch: `feature/dashboard-v0.1`.
- HEAD and base (`git merge-base HEAD main`):
  `426ecc34078d5e10a34bfa29e82ace40cfea15db`.
- Stage 1E started with the existing uncommitted Dashboard delivery. It did not
  start clean and does not claim otherwise. No other worktree or stash was changed.
- Runtime: Node v24.22.3, npm 11.19.1; installed local dependencies were reused.
- Inspected package scripts, Vite config, both TypeScript configs, the offline
  guard and production source before execution. No install command was run.
  `--ignore-scripts` suppresses pre/post lifecycle hooks while explicitly requested
  scripts execute; nested npm invocations inherit npm configuration.

Commands ran from `dashboard/` unless otherwise specified:

| Final regression | Actual result |
| --- | --- |
| `npm --ignore-scripts --offline run typecheck` | PASS |
| `npm --ignore-scripts --offline test` | 10 passed, 0 failed, 0 skipped |
| `npm --ignore-scripts --offline run build` | PASS; Vite 8.0.13, 27 modules transformed |
| Root: `python3 dashboard/scripts/check_offline.py` | PASS; 56 locked package entries, 12 production TS/TSX sources |
| Root: `git diff --check`, plus whitespace checks over all 27 candidate text files | PASS |
| Candidate scope / generated-file exclusions | PASS; inventory below |
| Stage 1E source/config/test hash comparison before/after documentation edits | PASS; no production logic, config, lockfile or test changes |

Build output: `dist/index.html` (1.02 kB), external CSS (12.87 kB), JavaScript
(205.41 kB); generated output remains ignored. Frontend tests use Node and React
server rendering, not a real-browser runner. No external network, brokerage,
credential access or financial-module tests were needed or performed.

## Exact candidate Git inventory

Relative to HEAD: one tracked modification (`docs/PROGRESS.md`) and 26 untracked
new Dashboard files. Nothing is staged. Stage 1E itself edits only
`dashboard/README.md`, `dashboard/VERIFICATION.md` and `docs/PROGRESS.md`.

```text
docs/PROGRESS.md
dashboard/.gitignore
dashboard/.npmrc
dashboard/README.md
dashboard/VERIFICATION.md
dashboard/index.html
dashboard/package-lock.json
dashboard/package.json
dashboard/scripts/check_offline.py
dashboard/src/App.tsx
dashboard/src/components/Icon.tsx
dashboard/src/components/ThemePicker.tsx
dashboard/src/components/ui.tsx
dashboard/src/locales/zh-CN.ts
dashboard/src/main.tsx
dashboard/src/model.ts
dashboard/src/pages/Health.tsx
dashboard/src/pages/Overview.tsx
dashboard/src/pages/Portfolio.tsx
dashboard/src/pages/Strategies.tsx
dashboard/src/preferences.ts
dashboard/src/styles/app.css
dashboard/src/styles/tokens.css
dashboard/tests/boundaries.test.ts
dashboard/tsconfig.json
dashboard/tsconfig.test.json
dashboard/vite.config.ts
```

All ignored files were enumerated through Git without reading cache contents.
Snapshot: `.ruff_cache/` 9 files, `dashboard/.npm-cache/` 61,
`dashboard/.test-build/` 11, `dashboard/dist/` 3, `dashboard/node_modules/` 652.
These generated/cache/dependency files are excluded from the candidate inventory;
no forced additions, cleanup, install, staging, stash or other-worktree changes
were performed. Counts describe this local snapshot, not expected repository files.

## Scope, limitations and delivery readiness

The delivery is an isolated Chinese React/TypeScript/Vite UI with four page layouts,
reusable components, design tokens, themes, accessible navigation, explicit unknown
states, frontend tests/config/lock and Dashboard documentation. The only change
outside `dashboard/` is its milestone entry in `docs/PROGRESS.md`. Broker, Risk,
Kill Switch, Contract A/B, execution and financial calculations are unchanged.
No data API, broker/order integration, credentials, polling, analytics, paid service
or application network-fetch capability is introduced. Appearance is the only
persisted browser state. Same-origin Vite development/HMR is not broker access.
CSP is defense in depth, not an OS network sandbox or a full security certification.

No remaining blocking finding is identified for a **Stage 1 frontend Git commit
and PR review**. Manual acceptance is operator-reported; independent automation,
full accessibility audit, cross-browser coverage, fresh offline `npm ci` validation
and dependency vulnerability assessment remain unverified. Successful regression
uses the installed dependency tree and does not prove a clean installation.
These limits do not constitute approval for deployment, trading or Phase 2.
No commit, push, PR or merge has been performed; Git delivery is ready for the
separately authorized next step. The independent audit verdict remains historical
CONDITIONAL with the local finding dispositions documented above.

---

# Historical Stage 1B evidence (superseded where noted above)

# Stage 1B local verification — 2026-11-12

## Visual repair follow-up — 2026-11-12

The initial browser preview failed visual acceptance. Investigation found that
the CSS imports existed and matched the component selectors, but Vite's CSS
module transform injects inline style elements. The HTML CSP permits only
`style-src 'self'`, so the development loading path conflicted with CSP. Without
the styles, the sidebar layout, skip-link hiding and SVG dimensions were lost.
The original SVG component also lacked intrinsic width/height attributes.

Repair: move the two stylesheets from JavaScript imports to ordered same-origin
HTML stylesheet links, retaining the strict CSP; add 20x20 intrinsic SVG dimensions
and a 48px CSS ceiling; hide the skip link with clipping until `:focus-visible`;
make the local-note icon's height match its width. Existing App markup, tokens,
responsive breakpoints, theme handling and financial states remain unchanged.

The environment now has Node v24.22.3, npm 11.19.1 and installed dependencies.
Actual new results supersede the earlier missing-tool blocker below:

- `npm run typecheck`: passed.
- `npm test`: 10 passed, 0 failed, including intrinsic dimensions for all nine
  icons and the external stylesheet/CSP loading regression.
- `npm run build`: passed with Vite 8.0.13; output contains an external CSS link
  and no inline style block.
- Vite transform assertions confirmed the old module-loading path injects styles
  and the direct CSS path does not. Its middleware setup logged a sandbox-denied
  auxiliary WebSocket listener; the transformation assertions still completed.
- Live loopback HTTP checks confirmed the existing 5173 server returns the fixed
  HTML and both raw stylesheets, including desktop/sidebar, focus, mobile and
  dark-mode rules. A new server could not bind inside the sandbox; an authorized
  retry confirmed the port was already occupied, so the existing server was used
  without stopping or replacing it.
- Browser automation could not attach: `The browser access host is unavailable`.
  No screenshots, computed dimensions, desktop/mobile rendering acceptance or
  interactive light/dark/focus verification are claimed. Browser visual review
  remains required. HTTP/source checks do not substitute for visual acceptance.

No dependencies were added, no CSP policy was weakened, and no broker or trading
module was touched. No commit, push, PR or merge occurred.

## Checkout identity

- Repository: `https://github.com/liltonyli/AlphaForge.git`.
- Dedicated worktree: `/Users/tonyli/Desktop/AlphaForge/AlphaForge-dashboard-v0.1`.
- Branch: `feature/dashboard-v0.1`.
- Starting and delivery HEAD: `426ecc34078d5e10a34bfa29e82ace40cfea15db`.
- Initial `git status --short`: empty. Implementation remains uncommitted.

## Executed checks

| Check | Actual result |
| --- | --- |
| `python3 dashboard/scripts/check_offline.py` | Passed: 56 lock package entries; 12 production TS/TSX files; local import references, integrity fields, selected source guards |
| Bundled TypeScript 5.9.3 parser, through the local JavaScript tool | Parsed all 14 TS/TSX files (production, config, tests); no syntax diagnostics |
| Production `model.ts` and `preferences.ts`, transpiled in memory with that compiler and evaluated with Node assertions | Passed: route parsing/fallback, scope without observations, theme parsing/resolution, denied storage and preference persistence |
| Existing local Python 3.12 environment's `ruff check .` | Passed |
| Existing local Python environment's `ruff format --check .` | Passed |
| `git diff --check` | Passed |
| `npm ci --offline` | Could not start: `npm: command not found`, exit 127 |
| `npm run typecheck` | Could not start: `npm: command not found`, exit 127 |
| `npm test` | Could not start: `npm: command not found`, exit 127; eight authored React/Node cases remain unexecuted |
| `npm run build` | Could not start: `npm: command not found`, exit 127 |

The TypeScript compiler used for the supplemental checks was already installed
with IntelliJ IDEA at
`/Applications/IntelliJ IDEA.app/Contents/plugins/javascript-plugin/jsLanguageServicesImpl/external/typescript.js`.
Those checks did not use the project's unresolved npm dependencies. The standalone
JavaScript tool could not import React, Vite or TypeScript by package name. An
initial in-memory `data:` module import was unsupported by that tool; production
pure modules were instead transpiled to CommonJS and evaluated in isolated VM
contexts. No files or runtime packages were downloaded.

The first Ruff pass on the new static-guard script found a long line and formatting
differences. The script was formatted, then both checks passed. A source review
also fixed skip-link navigation so moving focus does not replace the active route.

## Limits and audit handoff

Static checks and pure-module assertions do not establish runtime React behavior,
complete TypeScript correctness, a working npm lockfile installation, a successful
production bundle, browser rendering quality, keyboard interaction or WCAG
conformance. No screenshots or preview URL are represented as verified. The full
npm suite, clean lockfile installation, build, browser/manual checks listed in
`README.md`, and an independent accessibility audit remain pending on a machine
with Node/npm and the cached packages. No Python financial or broker tests were
needed or run for this frontend-only change. No fake SDK or brokerage connection
was introduced.

The change is ready for an independent Astra High **source and boundary audit**,
with the above frontend runtime blockers disclosed. It is not verified for
production acceptance. No independent audit, investor approval or collaborator
approval is claimed.

No API, provider, broker, risk, kill-switch, contract, execution or financial
calculation module was modified. No TWS, account, credentials, network dependency
installation, spending, commit, push, PR, merge or deployment occurred. Stage 1B
implementation stops here pending review and the blocked verification steps.
