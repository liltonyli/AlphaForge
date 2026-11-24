# Independent audit handoff — Dashboard V0.2

## Current reduced-scope acceptance

AF-AUD-01 remains **OPEN** for full Research integration. Its reader, validator
and configuration input have been removed from V0.2. Their last implementation
and regression suite are preserved at `3aa92d3401d5e13494b1cca100bab8fed5e0943a`.
The following checks cover the reduced delivery:

1. Run the Dashboard backend suite with synthetic inputs. The research tests
   place a complete producer publication and a rehashed forgery in the working
   directory and prohibit file opens during calls to all three API adapters.
   Check that the old CLI option is rejected, health reports UNAVAILABLE, and
   the fixed research response contains an empty list.
2. Trace the fixed GET routes and verify that only the approved display snapshot
   feeds account, positions and SPY quote evidence. Check unknown paths, static
   assets, Host/Origin, methods, directory identity and connection deadlines.
   The prior AF-AUD-02/03 closures apply only to their original filesystem and
   application-level HTTP scopes.
3. Verify the five Chinese pages against the built frontend. Check the unavailable
   Strategies notice, refresh, navigation, themes and read-only Trading page.
   Browser interaction acceptance and real IBKR integration are **NOT VERIFIED**.
4. Recompute the protected inventory against the original feature base and run
   the hash-pinned frontend client guard. Use synthetic evidence only.

## Historical handoff

> Historical implementation handoff below, preserved for the audited revision
> `eee6baca8e4be0e354c42c4ad132c31a7aaae596`. The subsequent independent audit returned
> NO-GO with AF-AUD-01 (blocking MEDIUM), AF-AUD-02 (LOW) and AF-AUD-03 (LOW).
> See [targeted remediation and re-review](AUDIT_REMEDIATION.md) for the 2026-11-23
> changes. Implementation verification is not independent acceptance; browser QA and
> targeted re-review remain outstanding. Real-data integration remains NOT VERIFIED.

## Scope and baseline

- Repository: `liltonyli/AlphaForge`.
- Independently verified origin/main: `025cbb534304ad25c1a4bd7c25b5a8b7da356d65`.
- Branch: `feature/dashboard-v0.2-readonly-integration`.
- Worktree: `/Users/tonyli/Desktop/AlphaForge/AlphaForge-dashboard-v0.2`.
- Existing V0.1 worktree, original main and all IBKR worktrees were not modified.
  Preexisting tracked PROGRESS changes in main and two deployment/preflight worktrees,
  five stashes and stale registered worktrees were left intact. No worktree pruning occurred.
- No push, PR, merge, deployment, order, Broker connection or TWS setting change.
- No private result selection, raw evidence, Paper BUY durable slot, approval, credential,
  `.env` or execution database was read or modified. Public repository source was inspected.
- No subagents or independent acceptance reviewers were invoked; this is implementation
  and local verification only. Astra High independent acceptance is pending.

## Implemented architecture and file map

```text
Owner-selected redacted result.json + explicit approved byte hash
          |  offline CLI; no reference following; no Broker imports
          v
Dashboard-only private snapshot.json (0700 directory, 0600 file, atomic replace)
          |                         selected complete research run directories
          |                         exact COMPLETE inventory + all SHA-256 checks
          +-------------------------+
                                    v
Python stdlib fixed loopback GET API + built frontend, one origin
                                    v
React validated typed client -> five Chinese read-only pages
```

| Files | Responsibility |
| --- | --- |
| `dashboard/backend/__init__.py` | Isolated package boundary |
| `dashboard/backend/safeio.py` | Bounded descriptor-relative reads, strict JSON, no links/special files |
| `dashboard/backend/schema.py` | Exact public-result projections, private snapshot schema and freshness |
| `dashboard/backend/export.py` | Explicit offline Owner-selected byte-hash admission and atomic publication |
| `dashboard/backend/research.py` | Existing COMPLETE protocol verification and narrow research summary |
| `dashboard/backend/server.py` | Fixed GET routes, Host/Origin checks, safe static files, no-store/CSP/security headers |
| `dashboard/backend_tests/*` | Synthetic contract, filesystem, research, architectural and loopback HTTP tests |
| `dashboard/src/api.ts`, `data.tsx`, `components/Evidence.tsx` | Validated bounded client, request lifecycle, exact financial rendering and source metadata |
| `dashboard/src/pages/*`, `App.tsx`, `model.ts`, `components/Icon.tsx`, `locales/zh-CN.ts`, `styles/app.css` | Existing four pages integrated, fifth Trading placeholder, preserved themes/navigation |
| `dashboard/tests/*` | Existing and new Node/React rendering and client regression checks |
| `dashboard/scripts/check_offline.py`, `api-client.sha256` | Narrowly reviewed networking exception |
| `dashboard/scripts/check_protected.py`, `docs/protected-*.json` | Reproducible protected inventory evidence |
| `.github/workflows/ci.yml` | Separate Dashboard backend job; existing frontend tests/build include new files |
| `.gitignore`, `dashboard/.gitignore` | Exclude private display publications and local caches |
| `dashboard/package*.json`, `index.html` | V0.2 version metadata and retained CSP/local entry |
| `dashboard/README.md`, `VERIFICATION.md`, `docs/*`, `docs/PROGRESS.md` | Usage, contracts, synthetic examples, actual evidence and handoff |

No dependencies were added. React 19.2.6, TypeScript 5.9.3 and Vite 8.0.13 remain pinned.
Python dependency pins and all protected paths are unchanged.

## Protected source and deployment binding

Before and after: **147 files**, identical per-file inventory.

| Existing algorithm | Before = after |
| --- | --- |
| BUY / quote probe: sorted file-hash mapping, compact sorted JSON | `d515156a42b4863144ce9ed533d39f8741150b742945a7b1931797b7dcc37063` |
| Account deployment artifact: sorted file-hash mapping, default-spaced sorted JSON | `0a3b5a56c7f279abfde444c0479c37410fa1ba8d80cd0e3d57999ee42a9387da` |

`check_protected.py` executes only extracted pure digest function ASTs, not imports or
entry points from the protected modules, then compares every file to the predevelopment
inventory. No source file under `src/**/*.py`, `tools/**/*.py`, `pyproject.toml` or `uv.lock`
was added or modified.

Additional binding inspected in public source:

- `tools/ibkr_paper_buy_once.py` derives deployment SHA-256 from
  `str(ROOT.resolve()) + ":" + approved_source_digest`.
- `account_positions_gate.py` validates accepted artifact root, digest, issuer/claims,
  expiry/revocation and in-process binding identity; it requires immutable deployment.
- A new worktree path therefore does **not** inherit an old deployment authorization,
  even with identical source bytes. Existing actual approval/state was deliberately not read.

Conclusion: the source inventory is preserved and existing worktrees were untouched.
This does not assert that any existing Paper BUY authorization is valid, unconsumed,
current or portable. Deployment acceptance and durable-slot state remain unassessed.

## Review priorities and limits

1. **Source release/trust:** Owner path/hash approval is a procedural control, not
   authentication. Public results can be forged by a local writer. Completion/cleanup
   fields are checked for internal consistency, not independently replayed from raw evidence.
   Source assertions always remain LIMITED. Account time is unknown. Quote contract/type
   are not published and cannot be independently verified here. Empty holdings are only
   a completed source-report assertion, never authenticated current holdings proof.
2. **File boundary:** review ancestor no-follow walks, regular-file/link/count/size checks,
   read fingerprints, full rereads, directory swaps, atomic replace/fsync, exact directory
   permissions and strict field allowlists. No private-directory search or evidence traversal.
   Filesystem consistency is bounded correspondence, not protection from a hostile same-user
   process that controls both bytes and timestamps or replaces the service itself.
3. **Network boundary:** fixed 127.0.0.1 binding, exact Host/Origin, no wildcard CORS,
   same-origin fetch and CORP, no state-changing methods, request/response bounds, no-store,
   sanitized errors and fixed static routes. Python HTTPServer is single-process/local
   tooling, not an Internet-hardened or authenticated multiuser server. Another local process
   can request data or cause bounded denial of service. Loopback is not OS isolation.
4. **Execution boundary:** no Broker imports, outbound connect calls, core strategy execution,
   acquisition, risk mutations, orders, approval tokens, TTY wrappers or recovery routes.
   Trading's draft/review/approval/reconciliation stages are descriptions only.
5. **Financial semantics:** exact Decimal strings; no missing-to-zero conversion; no derived
   real P&L; net liquidation distinct from cash/buying power; research always separated.
   UTC/future validation and 30-second display policy preserve original source status.
6. **Functional contribution:** test the real built frontend against no source, synthetic
   valid/stale snapshots and corrupted snapshots; browse all five pages, small-screen menu,
   keyboard focus, theme choices and refresh timeout/error paths. Browser tooling was
   unavailable during implementation; Node SSR/static checks are not browser proof.
7. **CI and regressions:** results are in `../VERIFICATION.md`. CI definitions were changed
   but remote CI was not run. 64 existing core tests were skipped for their required OS-denial
   verifier. Green synthetic checks would not prove real Broker integration.

## Acceptance classification and next step

- **GO for independent offline code/security audit** and local synthetic evaluation.
- **NO-GO for release/real-data operational use pending independent Astra High acceptance
  and browser QA.** This is the software acceptance gate, not an unimplemented code module.
- **Real-data integration: NOT VERIFIED.** No real source was authorized/imported, and no
  Broker connection was made. See `EXPORT.md` for the exact separate Owner action required.
- Targeted remediation stays on this branch. After independent acceptance, prepare one PR
  containing frontend/backend CI and require Owner manual merge. This task stops before push/PR.
