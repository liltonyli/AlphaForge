# IBKR SDK validation and offline observation adapter V1

Status: offline, synthetic, non-authorizing. Independent Astra High audit is
pending. IBKR Paper Execution and all Live Trading remain **NO-GO**.
No SDK, protobuf, or other dependency was added to AlphaForge; `uv.lock` is
unchanged. No expenditure, account access, TWS connection, order action, push,
PR, or merge is authorized by this work.

## Stage A: source-runtime validation

The supplied official source directory was
`~/Applications/TWS API 1052.01/source/pythonclient`. Its `setup.py` declares
package `ibapi`, author `Interactive Brokers LLC`, GPL-3.0-or-later,
version from `ibapi.get_version_string()` = **1052.1**, and the exact dependency
`protobuf==7.36.2`. Generated messages also check protobuf runtime **7.36.2**.

The project's existing locked runtime was Python **3.12.16**, protobuf
**7.36.2**. It had no installed `ibapi` distribution metadata. An isolated
`venv --without-pip` used the same interpreter and byte-for-byte copies of the
SDK's `ibapi` source, existing `google` runtime package, and existing protobuf
metadata. The actual tested import location was:

```text
/private/tmp/alphaforge-ibkr-validation/venv/lib/python3.12/site-packages/ibapi
```

This is an explicitly staged source installation, not a pip/wheel build or an
independent verification of a pre-existing user installation. No dependency
upgrade or downgrade was performed. No third-party SDK code is committed.
All **235 Python source files** matched the supplied source byte-for-byte.
The local sorted source-hash manifest SHA-256 is
`247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`;
`setup.py` SHA-256 is
`ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.
These identify local files, not a vendor signature or authenticated download.

The final `tools/validate_ibkr_sdk.py` run executed **7 unittest tests**, all
passing in **0.042 seconds**. These are actual assertions against official SDK
classes, not unconditional success strings:

| Test | Assertions |
| --- | --- |
| Identity/dependency | Exact Python patch version, SDK version, actual import directory, runtime version and installed protobuf metadata; AST-parsed package name, author and exact dependency declaration |
| Disconnected client | Import `EClient`/`EWrapper`; construct wrapper and client; wrapper identity matches; `isConnected()` is false and `conn is None` |
| Protobuf modules | Discover exactly 200 `_pb2` modules; import every module; each has message descriptors |
| Nonempty round-trips | Populate every singular scalar field in seven callback message classes; wire bytes are nonempty; restored message equality, field presence and exact scalar equality all hold |
| Nested round-trips | Real OpenOrder contains Contract (conId 756733, SPY, STK, USD), Order (DUSYNTHETIC, clientId 5, permId 998877, quantity `3.125`) and OrderState (`Submitted`); restored message and selected nested fields match exactly; signed Position `-1.25`, avgCost 410.125 and nested Contract match |
| Incompatibility detection | Synthetic generated-code version 99 raises `VersionError`; invalid protobuf bytes raise `DecodeError` |
| Isolation | Scrubbed environment; credential paths cannot be opened; a known existing user source file raises `PermissionError`; IPv4, IPv6 and Unix socket creation each raises `PermissionError` |

The seven nonempty callback classes are ManagedAccounts, AccountSummary,
AccountSummaryEnd, OpenOrder, OrderStatus, Position and ErrorMessage.
Scalar strings were `SYNTHETIC-<fieldName>`, integer fields 123, float fields
12.5. They exercise protobuf encoding, not financial validity. The separate
nested test uses the meaningful synthetic values above. OpenOrdersEnd and
PositionEnd have zero fields; their empty encodings were explicitly checked,
and were not counted as nonempty round-trip evidence.

### Isolation and reproduction

A macOS Seatbelt profile denied all network operations and reading user data
outside the interpreter tree, including credentials and the original SDK.
`env -i` supplied only an empty temporary HOME, system PATH and bytecode flag;
Python ran with `-I`. A Python audit hook additionally denied all `socket.*`
audit operations before importing any SDK code. No connection was attempted.

The initial default-deny profile exited before Python started. A subsequent
isolation assertion incorrectly expected `PermissionError` for nonexistent
credential files; those correctly raised `FileNotFoundError`. Another assertion
showed that Seatbelt network denial alone still permits allocating an unconnected
socket; the audit hook closes that gap. These harness failures were corrected
before Stage B. SDK assertions passed; no SDK/runtime failure was bypassed.
The six-test Stage A gate passed before the feature worktree was created; the
final seven-test script additionally covers nested messages.

The retained local evidence directory is
`/private/tmp/alphaforge-ibkr-validation`; it is temporary and outside Git.
It contains the isolated venv, `sdk_setup.py`, `source_hashes.json`, runner and
`isolation.sb`. The final profile used on this Mac is:

```scheme
(version 1)
(allow default)
(deny network*)
(deny file-read-data
    (require-all
        (subpath "/Users/tonyli")
        (require-not (subpath "/Users/tonyli/.local/share/uv/python"))))
(deny file-read-data (subpath "/Library/Keychains")
                     (subpath "/private/var/db/ConfigurationProfiles"))
(deny file-write*
    (require-not (subpath "/private/tmp/alphaforge-ibkr-validation")))
```

To reproduce in that retained environment, copy the committed runner to
`/private/tmp/alphaforge-ibkr-validation/validate_sdk.py`, then execute:

```sh
/usr/bin/sandbox-exec \
  -f /private/tmp/alphaforge-ibkr-validation/isolation.sb \
  /usr/bin/env -i HOME=/private/tmp/alphaforge-ibkr-validation \
  PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
  /private/tmp/alphaforge-ibkr-validation/venv/bin/python -I \
  /private/tmp/alphaforge-ibkr-validation/validate_sdk.py
```

Rebuilding the temporary environment requires `python -m venv --without-pip`,
copying the supplied `ibapi` tree to its site-packages, copying the existing
`google` tree and `protobuf-7.36.2.dist-info` unchanged, and copying official
`setup.py` to `sdk_setup.py`. Exclude `__pycache__`, compare every source file
and record SHA-256 hashes before running. Paths and patch-version assertions
are intentionally specific to this validation host. The runner is not a
portable OS sandbox launcher and must not be run with credentials accessible.

Unvalidated SDK behavior: packaging/build/install tooling, authenticated source
provenance, socket transport, handshake/server-version negotiation, decoder and
wrapper dispatch, live callback ordering and omissions, TWS/Gateway versions,
server behavior, and any order API. Runtime compatibility here covers imports,
disconnected initialization and protobuf serialization only.

## Stage B: synthetic callback snapshot

Base: `1b05b3fe3512f6684b70def5ebb0a6a2186796a2`, independently confirmed
with `git ls-remote origin refs/heads/main` before worktree creation.
Branch: `feature/ibkr-offline-observation-v1`.
Worktree: `/private/tmp/alphaforge-ibkr-offline`.
The final local commit hash is reported in the delivery; this document is part
of that commit. Existing untracked assessment documents in the main worktree
were preserved.

`alphaforge.ibkr.observations` defines frozen, bounded projection records.
It never imports `ibapi`, creates EClient, reads credentials, opens a socket,
or calls a transmission/modification API. Stage A alone creates a disconnected
EClient as required by its validation task.

`replay(policy, events)` folds once and requires a complete snapshot by default.
`replay(..., complete=False)` exposes partial/faulted diagnostics only.
`reduce(snapshot, event)` independently reconstructs the preceding trace,
rejects a modified projection and returns a new immutable snapshot. Full replay
and every incremental prefix are compared by tests. Existing exact bounded
Decimal validators and isolated Decimal arithmetic context are reused, without
Alpaca UUID conversion or changes to the existing execution/risk/ledger code.
This is observation consistency checking, with no financial posting, risk
calculation, order intent, order submission, or execution authorization.

### Callback scope and identity

`Policy.account` pins the exact expected native broker account ID; it is not
an IBKR login username, password or other login credential. V1 admits only the
ASCII `DU[0-9]+` or `DUR[0-9]+` Paper ID profiles, within the existing
32-character bound, with a nonempty digit suffix and no fixed digit count.
The supplied official SDK's local samples use the DU shape: Testbed/Program.py
uses `DU111519`, and Testbed/FaAllocationSamples.py uses `DU6202167` and
`DU6202168`. These are source examples read offline, not observed accounts;
they do not establish a universal fixed digit count. No network documentation
lookup, SDK installation, credential lookup or account discovery was performed.

DUR support uses the operator's supplied evidence that Client Portal explicitly
labels a DUR-prefixed value as the Paper Trading Account Number, separately from
the Paper Trading Username. This evidence was not independently inspected through
a Portal login or a real TWS connection. It justifies adding this one literal
prefix; it does not establish a complete IBKR account-format specification.
New tests use fictional DU/DUR numbers, for example `DUR1234567`. Usernames and
other prefixes remain outside the supported profile. No identifier is normalized,
truncated, rewritten or inferred; leading zeroes and the entire prefix remain significant.

The policy is validated before any replay event, including partial replay and
incremental reduce. managedAccounts must equal that one validated pin exactly;
accountSummary, openOrder and position must also equal it. A different valid
DU/DUR ID (including the same digits with a different prefix), extra managed
accounts, a live U ID, numeric-only ID or caller label
cannot substitute for the pin. orderStatus has no native account field: its
existing clientId/orderId/permId binding to a prior pinned-account openOrder is
preserved, and reduce reconstructs the original policy/event binding. The pin
is explicitly supplied configuration, never automatically selected from an
incoming callback or loaded from login credentials. Native IDs are retained
unchanged, with no case folding, trimming or UUID conversion.

Format and exact agreement are necessary synthetic scope checks. They cannot
prove that an actual TWS/Gateway session is Paper or authenticate the caller's
pin. That requires separately authorized runtime verification. All Paper
execution and Live trading remain NO-GO. The old `DUSYNTHETIC` fixture was an
alphabetic label; adapter tests now use fictional numeric `DU1234567` without
altering the existing financial, lifecycle, marker or replay assertions. Stage A's
historical protobuf string placeholders only test serialization and are not
account-admission evidence.

| Native callback | Supported projection and rules |
| --- | --- |
| connectAck / connectionClosed | One initial connection acknowledgement; immutable positive generation; closure retained and invalidates completion even before acknowledgement; no reconnect within a trace |
| managedAccounts | Exactly the policy's one account; multiple, foreign, repeated, blank or trailing-comma account lists fail closed |
| accountSummary / accountSummaryEnd | One exact reqId; exact account; requested `(tag, currency)` keys; raw numeric string retained; all requested keys plus matching end marker required |
| openOrder | Selected order fields retain account, clientId, orderId, permId, parentId, quantity, orderState status and selected Contract identity; unique clientId/orderId and unique permId |
| orderStatus | All eleven native scalar fields retained; binds to prior openOrder by clientId/orderId and permId; exact quantities conserved; fill progress and observed status progression consistent; identical repeats retained in trace and are idempotent in projection |
| openOrderEnd | Required even for an empty order snapshot; every openOrder needs a matching status; no later order/status callback in V1 |
| position / positionEnd | Native account, selected Contract, signed Decimal quantity and native avgCost retained; unique account/conId; explicit end marker required even for empty positions |
| error | Native reqId, millisecond errorTime, code, text and advanced rejection JSON retained; only codes 2104/2106/2158 with reqId=-1 and no advanced rejection remain informational; others invalidate completion |

Synthetic envelope generation and sequence are local metadata, not IBKR
callback fields. Sequence starts at one, is contiguous and strictly increasing.
Wrong-generation, skipped/repeated/reordered sequence numbers fail closed. A new
connection requires a fresh caller-selected policy and trace; V1 has no durable
cross-trace generation allocator or proof that the caller chose a fresh value.

Account summary supports explicitly requested numeric tags: NetLiquidation,
TotalCashValue, BuyingPower, AvailableFunds, ExcessLiquidity,
GrossPositionValue, MaintMarginReq and InitMarginReq. Currency remains distinct
and is never converted, summed, or treated as spendable funds. Non-numeric tags,
BASE aggregate pseudo-currency and multi-account summaries are unsupported.

Contract scope is the existing SPY, QQQ, NVDA, AMD, MSFT universe, `STK` and
USD; ETFs use the native `STK` security type. Positive conId is mandatory;
same conId with contradictory symbol/type/currency is rejected. Exchange and
primaryExchange are preserved; exchange may be absent in position callbacks.
Routing exchange differences do not redefine conId. Contract identity is
synthetically asserted, not independently looked up or authenticated.

Explicitly permitted clientIds include zero, but orderId must be positive and
permId nonzero. Identity is `(clientId, orderId)`, not orderId alone; permId
remains distinct. Manual/unbound TWS orderId=0, missing permId, parent/bracket
orders and capped market orders are unsupported. No identifier is converted to
an Alpaca identity or used to issue a request.

Quantities must be actual Decimal objects, and native price/cost callback fields
must be actual floats; strings, integers, Decimal substitutes and booleans in
those float fields are rejected. Summary numeric strings use existing bounded
signed parsing. Native binary float prices use their shortest
round-trip decimal representation for validation only; original callback fields
are retained. No exact exchange-price claim is made. Nonfinite, UNSET-like
large values, int sentinels, booleans, excessive precision/exponents, negative
prices/quantities, negative zero and malformed numbers are rejected. Signed
positions and signed summary amounts are permitted. No missing value is filled.

### Conservative boundaries

V1 is an initial snapshot reducer, not a full asynchronous TWS implementation.
It requires managedAccounts before account-bearing callbacks and openOrder
before orderStatus. It requires a matching orderStatus for every openOrder,
although native TWS can omit statuses. Updates after an end marker, revised
summaries/positions, repeated openOrder, order modifications, legitimate status
cycles, reconnect recovery, executions/commissions, FA accounts, account models,
fractional-order eligibility and complete Contract/Order/OrderState structures
are outside scope. The OpenOrder record is an explicit selected-field projection,
not a lossless SDK object or callback-to-SDK bridge.

The status consistency checks accept forward observed progress and terminal
observations; terminal mutations, backward progress, contradictory quantities
and fill-price changes without new fills fail closed. This deliberately rejects
some potentially legitimate broker streams rather than guessing their meaning.
Cancellation with remaining=0 and filled below original quantity is unsupported.
Errors or closure before connection acknowledgement remain faulted diagnostics;
they cannot complete or reconnect in the same trace. A native live collector
would need separate audited correlation, request scope,
loss detection, timestamps, freshness and reconnect evidence before using this
module. None is implemented or authorized here.

End markers certify only completeness of the supplied synthetic trace. They
cannot prove that an upstream caller did not silently drop callbacks and rewrite
sequence numbers, or that zero rows reflect the real account. Partial and
complete snapshots are both synthetic and non-authorizing. `complete=False`
is only for diagnostics. There is no trusted provenance, freshness or financial
readiness claim.

Default bound is 1,024 events; configurable maximum is 4,096. Accounts, clients,
summary keys, text and numbers are bounded. Replay checks the bound while
consuming an iterable, without first materializing it. Immutable tuples and
linear identity lookups suit a single-user small snapshot; incremental reduce
reconstructs prior facts and is intentionally not a high-throughput collector.

## Verification

The counts below record original V1 commit
`2e64a2c93725ffaaf6a768a6b2046aedceb8d549`. Identity guard remediation,
its before/after independent assertions and final regression results are
recorded separately in PROGRESS.md.

The locked runtime was reused with the worktree's `src` explicitly on
PYTHONPATH (the shared environment's editable install otherwise points to main):

```sh
PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=/Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv \
UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache \
/Users/tonyli/.local/bin/uv run --offline --locked --no-sync pytest -q
```

- Focused synthetic adapter coverage: 112 cases, including native Decimal/float
  type boundaries, nonfinite/sentinel values, account/client/request/contract
  conflicts, required end markers, safe/unsafe duplicates, event ordering,
  partial/terminal fills, pre-acknowledgement failure diagnostics, generation and
  iteration bounds, forged projections and hostile ambient Decimal context.
- Every incremental prefix is compared with independent full replay, and exact
  final events, native identity fields, numeric values, markers and failures are
  asserted. No unconditional success output is used as evidence.
- Final affected adapter/Decimal/financial-content/durable-paper/read-only/
  fake-execution selection: **715 passed**, three dependency warnings, 5.99
  seconds. This includes all 112 adapter cases.
- Final-source full Pytest: **4,959 passed**, 2,527 existing NumPy/pandas/calendar
  deprecation warnings, 178.72 seconds. PROGRESS.md records the same results.
- Ruff lint: passed. Ruff format check: passed, 180 files already formatted.
- `git diff --check`: passed. No network call is a unit test or compatibility
  evidence.

There is no independent audit approval. Stop after the local commit for
independent Astra High review. IBKR Paper Execution and all Live Trading remain
**NO-GO**.
