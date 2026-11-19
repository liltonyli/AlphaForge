# SPY live market-data read-only probe V1

This candidate is default OFFLINE / NO NETWORK. It adds a separate, bounded
Paper TWS market-data connection capability, not Paper BUY permission. Neither
synthetic tests nor a successful real observation authorize an order. No existing
BUY or account/positions gate is changed. No real Broker connection, TWS setting
change, paid service, purchase, order or merge is authorized by this delivery.

## Scope and trust boundary

Baseline: GitHub `main` was independently queried through the GitHub connector
on 2026-11-19 and resolved to `6b13cf0e1b1d72d308cbc4e29a0a2414b8e653e8`.
The dedicated branch is `feature/ibkr-spy-live-readonly-probe-v1`; worktree is
`/private/tmp/alphaforge-spy-live-readonly-probe-v1`. The original dirty worktree
is not modified.

Only `127.0.0.1:7497`, one explicitly selected nonzero dedicated client ID, one
local `LocalClientLease`, one connection generation and one connection are allowed.
The expected account is a DU/DUR numeric Paper account; managedAccounts must
match exactly and nextValidId must arrive. These facts and the port do not
cryptographically authenticate Paper. The Owner must personally inspect the
current Paper TWS session, exact account, Read-Only API enabled, automatic order
binding disabled and unused client ID at the controlling terminal. The code
cannot inspect or change these TWS settings. A malicious service listening on
7497 is outside this trusted local, single-owner deployment model. The cooperative
local lease does not prove that another unrelated program is not using the ID.

The Owner supplies a previously verified expected contract identity. It is
restricted to SPY / STK / USD / SMART / ARCA, positive conId and multiplier empty
or `1`, following existing `NativeContract` conventions. A single matching
contractDetails plus contractDetailsEnd is required before market-data requests.
No symbol discovery or fallback exchange is implemented.

## Independent read-only boundary

`_ProbeBoundary` derives directly from `_WireBoundary`, not `_BuyBoundary`.
Its entire method/message allowlist is startApi (71), reqContractDetails (9),
reqMarketDataType (59), reqMktData (1), cancelMktData (2), plus local disconnect.
It permits only five encoded request frames. Official protobuf payloads are
precomputed from the exact fixed requests and compared before transport. Mutated
SDK contracts/options cannot expand the request. SDK helpers are enabled only
inside their matching operation; all other public EClient methods remain denied.
Order placement, order cancellation, automatic binding, account modifications,
funding and subscription purchases are not capabilities of this boundary.

The probe explicitly sends reqMarketDataType(1), then streaming reqMktData with
empty generic ticks, snapshot=false, regulatorySnapshot=false and no options.
There is no retry or reconnect. The pinned SDK source manifest, setup hash,
Python 3.12.16, protobuf 7.36.2, isolated macOS process and server range 219–226
reuse the repository's source-staging and negotiation constraints. Unsupported
encodings/versions fail closed rather than silently broadening acceptance.

Reused components: SDKBindings and pinned `stage_sdk`, `_WireBoundary`, official
EClient/EReader/Decoder, `FramedConnection`, `WireTrace` and completed write
receipts, CallbackBridge `Capture`/bounded native encoding, bootstrap dual-callback
validation, `LocalClientLease`, `OperatorTerminal` and `PrivateEvidence`.
The probe adds only its narrow projection and activation; it does not reuse
BUY authorization, execution state, financial observations or durable BUY slots.

## Observation and cleanup contract

A three-second handshake bound and three-second contract bound precede a full
1–15 second quote observation window (default five seconds). A fresh terminal
approval bounds the whole connection to thirty seconds. UTC and monotonic clocks,
source digest and lease are checked at physical connection/writes. The reader
also checks lease and transport deadlines. Each native packet must have been
acquired after its corresponding request's completed transport write. Account,
request, generation, client and lease bindings are checked when projecting.

LIVE_QUOTE_OBSERVED requires the explicit native marketDataType(reqId, 1) before
native bid tick 1 and ask tick 2, finite positive non-sentinel prices, bid <= ask,
and no frozen/delayed/permission-denial or other session failure. Every delayed
tick type 66–76 is rejected across price/size/generic/string callbacks. A missing
side, missing type, unexpected request, invalid contract or callback order fails.
Unknown callbacks/messages fail closed. Required protobuf fields must be present;
SDK sentinel/default conversion is not accepted as source evidence.

The entire window is observed even after a pair arrives. The runtime attempts
cancelMktData once, drains a bounded cancellation tail, disconnects and joins the
reader. Tail quotes never refresh the accepted pair; tail error/type signals can
invalidate it. Success requires a completed cancel transport write, physical close
attempt/confirmation counts with no close failure, expected native close callback,
reader termination, no pending queue/buffer, healthy lease and durable evidence.
Cancel has no broker acknowledgement callback: the evidence proves completed local
write and physical disconnect, not independently observed server-side cancellation.
If a fault already fenced the boundary, cancellation can be denied; disconnect is
still attempted and no success is possible. An unfenced descriptor/live reader
retains the lease until process exit. No automatic follow-up connection occurs.

Raw wire records and callback sources are retained privately, with scope, SDK and
software/source/deployment hashes, UTC receipt times, monotonic sequence and
request/generation/lease identity. Intent and approval are fsynced before network;
raw and result evidence are fsynced after cleanup. Evidence write failure cannot
return success. Standard output omits account and raw quotes. Evidence files are
0600 in a fresh 0700 attempt directory outside every Git worktree.

Callback receipt time is local acquisition evidence, **not an exchange timestamp**.
The result explicitly sets exchange_timestamp=null, order_freshness_established=false
and execution_authorized=false. A static native Live pair can demonstrate this
bounded read-only observation; it cannot establish exchange age, executable
liquidity or suitability for an order. No BUY gate consumes this result.

## Source and deployment approval impact

No existing source file, lockfile or BUY risk gate is modified. However, the
protected source inventory includes all `src/**/*.py` and `tools/**/*.py`, so
these additions change the aggregate source digest, including the digest the BUY
launcher would compute from this checkout. Historical source approval, installed
mirror and deployment authorization are NOT inherited. The current source digest
and exact installed path/deployment must receive a fresh review. Old installations
remain old artifacts and do not contain this probe. No deployment copy is made.
Independent technical review is separate from the Owner's later network approval.
No automatic invocation is added to CI, startup, schedules or the dashboard.

## Owner-only macOS commands (display only)

First inspect the offline description from the reviewed worktree/installation:

```sh
.venv/bin/python -I tools/ibkr_spy_live_quote_once.py --describe
```

After independent code audit, separate Owner approval, review of the new source
and installation, and manual confirmation of the current Paper TWS session, the
following is the proposed read-only acceptance command. It was NOT executed:

```sh
.venv/bin/python -I tools/ibkr_spy_live_quote_once.py --observe \
  --approved-source-sha256 '<NEW_REVIEWED_SOURCE_SHA256>' \
  --config '/ABSOLUTE/PRIVATE/DIRECTORY/spy-probe.json' \
  --evidence-root '/ABSOLUTE/PRIVATE/EVIDENCE_DIRECTORY' \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The config is a private 0600 JSON file in a 0700 directory outside Git. Required
fields are `account`, `client_id`, `contract`, `observation_seconds`. The contract
fields are `con_id`, `symbol`, `security_type`, `currency`, `exchange`,
`primary_exchange`, `multiplier`. Populate the actual independently checked
Paper account, dedicated client and conId; do not copy synthetic test identities.
There are no endpoint, regulatory snapshot, execution or consent fields.
The evidence parent must already exist with mode 0700 outside Git. The fresh
attempt directory is exclusive. Terminal approval is bound to its full scope,
source/deployment digest, fresh generation and current lease; stdin/file consent
is not accepted. Do not alter TWS settings as part of this command.

## Verification and review

The existing pinned-SDK verifier runs FakeSocket tests with a Python socket-denial
audit hook. The managed shell also restricts network access. These are synthetic
software tests, not real IBKR API acceptance. No listening broker substitute or
real socket is created. The test launcher itself has no real-connect test flag.

```sh
uv sync --locked --offline
.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient' \
  tests/test_ibkr_live_quote_probe_wire.py
```

Initial focused verification: 49 native/FakeSocket tests passed. Further final
verification and independent Astra/high findings are recorded in PROGRESS and
IBKR_SPY_LIVE_READONLY_PROBE_AUDIT.md; no audit acceptance is implied here.
Real TWS session identity, actual entitlement and end-to-end Live callbacks remain
unverified until separately authorized Owner acceptance. No PR is merged.
