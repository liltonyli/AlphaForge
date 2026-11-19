# Real Paper Account + Positions V1

This is a separately deployable, default-closed software candidate. Development,
software tests and code review do not approve a Broker connection. No deployment
acceptance, image hash, operator approval or consumed Attempt from R1 Single-User
V2 is transferable. No real connection was made during development.

## Scope and completion

Purpose: `account_positions_v1`. Policy: `single_user_account_positions_v1`.
Allowlist schema version: 1. Endpoint: `127.0.0.1:7497`, `paper_tws`, positive
nonzero client ID. One socket construction and one native connection attempt;
no retry, reconnect, configuration read/write, automatic binding or order API.
The pinned SDK is 1052.1; Python 3.12.16 and protobuf 7.36.2 are retained.
Native handshake negotiates version 219 through 226 and binds it to the same
scope, generation and lease epoch. This profile requires protobuf messages.

| Order | Allowed action | Exact arguments | Native outbound ID |
| --- | --- | --- | --- |
| 1 | Native hello / `startApi` | empty optional capabilities; approved client ID | API hello / 271 |
| 2 | `reqAccountSummary` | approved request ID, `All`, `NetLiquidation` | 262 |
| 3 | `cancelAccountSummary` | same request ID | 263 |
| 4 | `reqPositions` | none | 261 |
| 5 | `cancelPositions` | none | 264 |
| 6 | Safe local disconnect | none | no application request |

The real claims schema fixes Summary to `NetLiquidation` / `USD`. No missing
summary value is fabricated. Positions use the existing strict US equity/ETF
contract and initial universe validation. Unsupported holdings fail the attempt;
this does not silently omit holdings. A future broader universe or summary set
needs explicit review. Quantity and average cost are native observations, not
executable prices or a valuation model. Zero holdings require native
`positionEnd()` and produce an empty positions array.

The unchanged CallbackBridge retains protobuf and classic callback halves,
validates their correspondence and records packet identity. The existing reducer
runs with `complete=False` to validate identities, numeric values and duplicates.
An independent state machine requires Summary End followed by Positions End in
their acquired request windows. It never creates `openOrderEnd`, never marks the
original full Snapshot complete, and never returns an admission or sell permit.

Summary and Position account IDs must equal the sole managed account and the
approved account. Requests, callbacks and completion share one connection,
generation and lease. Extra callbacks, missing fields/Ends, wrong IDs, duplicates,
wrong ordering, stale generations, unknown packets, bounds, deadline and cleanup
failures invalidate the result. Safe disconnect still runs when request authority
has expired; failed subscription cancellation is not reported as success.

## Reuse and deliberate isolation

`PaperAccountPositionsAdapter` reuses the sealed start handoff, handshake-only
collector, SDK wrapper, wire packet/reader machinery, reducer, local lease and
cleanup. Shared code changes only add a sealed purpose vocabulary and let the
existing adapter start hook use its class-specific purpose; old defaults remain.

The separate gate is a versioned adaptation of the reviewed R1 V2 authorization
protocol. Its exact-type anchors, claims, scope, approval, deployment records and
consumed-attempt set are independent. Duplication of this security policy is
intentional here: parameterizing the historical gate would broaden this change
and couple its acceptance to a new request profile. Future common-policy changes
must review both gates. The native transport and evidence primitives remain
shared; the legacy scoped launcher remains unable to construct real sockets.

## Deployment contract (not authorization)

The new fixed bootstrap is `tools/ibkr_account_positions_once.py`. Its sole
installation root is the account-database home plus
`Library/Application Support/AlphaForge/R1-AccountPositions-V1`. It accepts no
argv/env override and requires isolated macOS execution. Technical review evidence,
owner deployment acceptance and per-attempt operator approval are separate roles.
The fixed `accept-deployment.py` entry (identical audited Bootstrap bytes) records
`SINGLE_USER_OWNER_ACCEPTED_PAPER_READONLY` only after a local owner TTY interaction.
It binds the complete image/manifest/source, retained technical evidence and fixed
read-only scope. It never creates Claims/Attempts or calls the runtime Gate.
See [the executable owner acceptance procedure](IBKR_ACCOUNT_POSITIONS_OWNER_ACCEPTANCE.md).
The normal Bootstrap requires this schema-2 release plus current Claims and a
fresh one-use Attempt; old `reviewer`/`ACCEPTED` records are explicitly rejected.
The source digest includes all Python sources/tools, pyproject.toml and uv.lock.
No trust anchors are installed in this repository. Calling the gate normally
fails before TTY, SDK, private inputs or sockets.

This retains the R1 single-user trust model: no dedicated UID, root launcher,
PF or production Seatbelt policy. Owner/root and arbitrary trusted Python are
outside its containment claims. Disk hashes prove correspondence, not reviewer
identity. This revision replaces the inherited independent-deployment-decision
requirement only at this profile's deployment boundary. A real run requires owner
deployment acceptance bound to retained technical review evidence,
current local TWS process/listener checks, exact Paper-session claims, and a new
TTY approval over the review intent. Recheck local identity before construction,
before each acquisition request, and after close. Authorization is checked at
construction/connect/send with exact artifact, dual clocks, scope and lease;
cooperative revocation uses the deployment lock. This does not authenticate the
Broker cryptographically or prove global settings across other clients.

Existing V2 images, install roots and private evidence are historical and must
remain untouched. This change does not build, install or activate a new image.

## Evidence and CLI

Private `intent.json`, `approval.json`, `raw.json` and `result.json` use the
existing exclusive 0700 attempt directory / 0600 files and fsync/readback checks.
Raw evidence retains native callback bytes, packet metadata, UTC/monotonic wire
acquisition times, request dispatches, scope, lease and versioned allowlist.
The final reference hashes the exact persisted raw bytes, including sequencing
metadata. Raw evidence is rechecked after result persistence. Failed publication
quarantines the result and cannot return public success.

CLI JSON includes only redacted account, Summary/Positions, collection/cleanup
status, fixed diagnostics and relative evidence references. It never prints raw
account/session IDs, local process paths, SDK errors or raw callbacks. All funding,
execution, trading, sell authorization and full-snapshot flags remain false.
Evidence is private and excluded from Git.

## Verification and adversarial acceptance

Generic CI runs the SDK-free tests. SDK acquisition tests explicitly skip without
the pinned fixture. macOS-only opt-in verification is:

```sh
python -I tools/verify_ibkr_account_positions.py --sdk-source /approved/sdk
```

Run it under OS network and credential denial, set `ALPHAFORGE_DENIED_CANARY` to
an unreadable synthetic canary, and use a private temporary test directory.
These controls are verification-only, not additions to the production trust model.
The verifier also rejects every Python socket audit event. All observations are
synthetic; no test makes a real Broker connection.

Independent directed review must check:

- Exact request arguments, encoded bytes, message IDs, one request/connection,
  cancellation and safe-close behavior; all order/config APIs denied.
- Managed/Summary/Position identity, same generation, End IDs, zero holdings,
  missing/duplicate/foreign/early/late callbacks and native pair validation.
- Approval replay/expiry, scope/lease/session mutation, old V2 anchors, missing or
  stale deployment, artifact replacement and revocation between checks and sends.
- Raw capture loss, queue/buffer residue, partial sends, reader or physical-close
  failures, lease retention, persistence corruption and public redaction.
- No fabricated order completion or funding/execution/sell authority; old gate
  regression and default-denied entry points; Linux versus macOS test boundaries.

Image/installation correspondence acceptance and owner-authorized real Paper
observation remain external blockers. Software success is not Broker acceptance.
