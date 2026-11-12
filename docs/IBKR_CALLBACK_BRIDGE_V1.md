# IBKR Paper read-only callback bridge V1

Status: offline implementation only. Independent Astra High audit is pending.
IBKR Paper Execution and all Live Trading remain **NO-GO**. No TWS connection,
account access, request transmission, whatIf, binding, order action, purchase,
push, PR, or merge was performed or enabled. TWS Read-Only API must remain
enabled in any separately authorized future session; this task cannot verify
that setting without connecting.

Base: `4e757f476834fa0641865daf8b880f2e8a3126d0`, confirmed by an actual
`git ls-remote origin refs/heads/main` before worktree creation.
Branch: `feature/ibkr-paper-callback-bridge`.
Worktree: `/private/tmp/alphaforge-ibkr-callback-bridge`.
The final commit SHA is supplied with delivery; no independent audit approval
is implied. Existing stashes, other worktrees and unrelated documentation remain
untouched. The audited `observations.py`, `pyproject.toml` and `uv.lock` are
unchanged.

## Acquisition boundary and use

`CallbackBridge` has no SDK import, client, socket, request or transmission API.
It accepts an explicitly supplied EWrapper class and generates an EWrapper-only
subclass that intercepts every public callback method, including unsupported and
future callback additions. It bypasses the SDK's default logging/no-op callbacks.
The selected classic signatures are checked against the inspected 1052.1 shape;
incompatible wrappers fail construction. It must never inherit or mix in EClient.

```python
from alphaforge.ibkr.callback_bridge import CallbackBridge
from alphaforge.ibkr.observations import Policy

# Fictional identity; this example does not import the SDK or connect anywhere.
policy = Policy("DU1234567", generation=7, reqId=41, clientIds=(5,))
bridge = CallbackBridge(policy, client_id=5)
# Only after explicitly loading a validated SDK:
# wrapper = bridge.wrapper(EWrapper)
# Deliver synthetic callbacks to wrapper; never create/connect EClient here.
report = bridge.observation()  # INCOMPLETE until all supported evidence exists.
```

The connection client ID is explicit, nonzero and separate from order client IDs.
Native order observations may include client zero only if explicitly allowed in
the observation policy; this creates no client-zero connection or binding action.
Each bridge and wrapper belongs forever to one generation and one initial request
set. There is no restart, request registration, ID allocation or request-ID reuse
API. Summary callbacks use exactly the policy reqId. Open-order and position end
markers have no native request ID; they cannot be safely correlated to overlapping
queries. Do not issue overlapping/repeated queries through a future collector.

Wrapper callbacks acquire a lock and retain their local entry order. Captures
record generation, contiguous arrival sequence, callback name, monotonic receipt
time, original positional/keyword arguments and any capture failure. Synthetic
generation and receipt metadata are not broker-supplied or authenticated. A stale
generation submitted to `receive` is retained with its original generation and
blocks completion. An old wrapper always routes to its old bridge. Cross-process
or cross-bridge generation uniqueness, request issuance, transport provenance and
protection against a caller deliberately relabeling callbacks are not established.

Source bytes use deterministic type-tagged JSON. Ordinary SDK instance fields,
including nested Contract/Order/OrderState fields beyond the reducer projection,
are copied without caller-owned aliases. Strings and Decimal spellings are
retained; floats use hexadecimal round-trip representations. This preserves the
decoded native float, not an original exchange decimal or transport wire packet.
Protobuf objects are retained as type-qualified deterministic serialized bytes,
including field presence, but are not projected. This is object evidence, not an
original network recording. Unrepresentable or oversized objects produce an
explicit evidence-loss finding, never a fabricated substitute or silent truncation.

Projection reads the frozen source, not the subsequently mutable SDK object.
Only the existing `observations.replay` reduces events, in their original relative
arrival order. Arrival sequences also retain source-only and unsupported callbacks;
the reducer has its own contiguous event sequence. No financial posting, exposure
calculation, risk engine, execution state machine or second reducer was added.

## Callback compatibility

All IDs retain their native namespaces: an order is clientId/orderId-scoped,
permId is a distinct broker order identifier, conId is a contract identifier, and
summary reqId is a request identifier. Error reqId is retained unchanged; it is
not silently treated as a summary ID or an order ID. No native identifier becomes
an execution permit. In particular, nextValidId is source-only handshake evidence.

| Native callback | Handling |
| --- | --- |
| `connectAck()` | Project ConnectAck; reducer requires one initial acknowledgement |
| `nextValidId(orderId)` | Retain and validate native integer; at least one is required; duplicates are inert; no order-ID allocator or event is created |
| `managedAccounts(accountsList)` | Exact single expected Paper pin, with no trimming or account selection |
| `accountSummary(reqId, account, tag, value, currency)` | Exact native scalar fields; reducer validates configured account/request/tag/currency and financial values |
| `accountSummaryEnd(reqId)` | Matching request and complete requested summary keys required |
| `openOrder(orderId, contract, order, orderState)` | Selected existing typed projection; full ordinary source fields retained; callback orderId must equal the actual integer order.orderId |
| `orderStatus(orderId, status, filled, remaining, avgFillPrice, permId, parentId, lastFillPrice, clientId, whyHeld, mktCapPrice)` | All native scalars preserved; existing identity, quantity and progression checks; identical duplicates remain in evidence and are idempotent in reducer projection |
| `openOrderEnd()` | Existing strict completion rule; every projected open order still needs status evidence |
| `position(account, contract, position, avgCost)` | Existing signed Decimal position and native float-cost projection; no missing field defaults are invented |
| `positionEnd()` | Explicit initial-position completion marker |
| `error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson="")` | Exact 1052.1 signature, including errorTime; existing conservative informational/fatal policy |
| `connectionClosed()` | Retained and invalidates completion; subsequent arrivals remain evidence |

Only a complete, consistent reducer result with valid acquisition evidence and an
observed nextValidId produces `COMPLETE` and a non-None snapshot. Every other
report is `INCOMPLETE`, with no published snapshot, original captures, projected
diagnostic events and fixed diagnostic codes. A complete report describes its
immutable captured prefix, scope and observation time; it grants no authority
and cannot promise there will be no later update or disconnect.

Legitimate native duplicates and missing callbacks are not automatically
contradictions. Identical orderStatus duplicates are supported. A legitimate
openOrder without orderStatus yields `reducer:incomplete_orders` rather than an
invented status. Repeated summaries/positions/openOrder, status-before-openOrder,
data-before-managedAccounts, post-marker updates, native status cycles and
reconnects remain unsupported native patterns, with the reducer's precise
diagnostic retained. Conflicting permId/order identity, conId economic identity,
accounts and financial quantities also remain INCOMPLETE. The existing reducer
can combine unknown and conflicting order evidence into one diagnostic; the
bridge does not guess which explanation is true or perform a repair.

Independent official-source inspection confirmed that protobuf decoder paths call
both a `*ProtoBuf` hook and, when decodable, the classic hook. All protobuf hooks
block COMPLETE in the default snapshot path, even if an accompanying classic
callback is supported. The handshake-only adapter now has a private opt-in for
exact generated NextValidId/ManagedAccounts/ErrorMessage pairs from one acquired
packet; it retains both captures, validates presence and agreement, and folds
only the classic half. See [handshake compatibility](IBKR_HANDSHAKE_ONLY_V1.md).
Capture packet_id/message_id are provenance metadata; original source bytes are
unchanged. Other protobuf callbacks remain unsupported in every mode.
This prevents absent protobuf fields or decoder defaults from being mistaken for
complete native evidence. The verification tool exercises actual SDK dual dispatch
offline. Other unsupported callbacks include updateAccountValue, updatePortfolio,
accountDownloadEnd, positionMulti, accountUpdateMulti, completedOrder, executions,
commissions, FA/model and market-data callbacks. They are intercepted and retained
within bounds; no account-bearing callback falls through an inherited no-op.

The official documentation confirms that orderStatus duplicates occur and status
changes need not all produce callbacks:
[IBKR Order Status](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/order-status).
The SDK's reqOpenOrders documentation describes client-zero binding;
[IBKR Modifying Orders](https://www.interactivebrokers.com/docs/tws-api/doc/orders/modify-order)
also distinguishes binding from reqAllOpenOrders. Neither API query scope proves
complete account-wide exposure. Report scope is explicitly `api_client` or
`api_all`, a caller-declared scope rather than proof a query ran. Manual/unbound
orders (including zero/negative orderId), missing permId, parent orders, unsupported
contracts and missing statuses remain incomplete. There is no account-wide scope.

## Bounds and deadlines

Policy max_events counts **all** native callback arrivals, including nextValidId
and unsupported callbacks: default 1,024, maximum 4,096. Default retained source
budgets are 65,536 bytes per record and 2,097,152 bytes total; hard configurable
ceilings are 262,144 and 8,388,608 bytes. The source encoder also bounds depth to
10, nodes to 4,096, collection fields/items to 512, and field-name length to 128.
These are source-byte and structural limits, not a claim that whole-process RSS
equals the byte budget. Captures, typed projections and temporary decoding have
bounded Python overhead in addition to source bytes.

Capacity exhaustion never evicts earlier evidence. It latches explicit loss and
prevents COMPLETE forever, even when another failure such as timeout came first.
Further payload retention stops at the event cap. Oversized individual records
retain metadata and an explicit loss marker rather than a truncated body.

A common monotonic deadline covers the handshake and all three initial snapshot
scopes from construction: default 10 seconds, configurable up to 60 seconds.
It cannot be extended by a callback or repeated reqId. Equality is expired.
Late arrivals remain captured within resource bounds and never restore COMPLETE.
Reports also check expiry without needing another callback; clock rollback or
invalid clock readings latch failure. This is a synchronous offline boundary,
not a background timer or a mechanism for stopping a real socket.

## Reproducible SDK strategy and actual verification

No new project dependency or SDK wheel build is necessary for this offline bridge.
The smallest tested strategy is an isolated temporary source-stage of the supplied
official SDK with the existing locked runtime. It avoids changing project-wide
dependencies and avoids claiming untested wheel/build compatibility.
`tools/verify_ibkr_callback_bridge.py` copies only the 235 verified Python source
files, verifies every staged hash, and imports SDK 1052.1 from that temporary
directory. It requires Python 3.12.16 and protobuf 7.36.2 (runtime and installed
metadata). The deterministic sorted/indented source-manifest SHA-256 is
`247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee`;
setup.py SHA-256 is
`ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4`.
These match the earlier independent SDK validation, not a vendor signature or
authenticated download. Staged sources are temporary, outside Git, and removed
after verification. The project environment is reused without installs.

```sh
PYTHONPATH=src \
UV_PROJECT_ENVIRONMENT=/Users/tonyli/Desktop/AlphaForge/AlphaForge/.venv \
UV_CACHE_DIR=/private/tmp/alphaforge-uv-cache \
/Users/tonyli/.local/bin/uv run --offline --locked --no-sync \
python tools/verify_ibkr_callback_bridge.py \
--sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The tool installs a Python socket audit denial before any SDK import and asserts
IPv4, IPv6 and Unix socket creation are forbidden. It never imports EClient or
reads account/credential paths. Its five functional unittest cases cover verified
source/runtime, every official callback signature and interception, actual SDK
Contract/Order/OrderState synthetic snapshot, real protobuf decoder dual dispatch
and wire-presence retention, and socket/client isolation. This is not a standalone
OS security sandbox; the earlier SDK validation documents its separate Seatbelt
isolation. No real transport/server compatibility is claimed.

Synthetic pytest scenarios are in `tests/test_ibkr_callback_bridge.py`; original
reducer tests are unchanged. Final actual counts and commands are recorded in
PROGRESS.md. Tests independently deliver SDK-shaped callbacks and assert results,
native identities, source bytes, markers, clocks, invalid values, bounds and absence
of transmission APIs. No network call is a unit test or compatibility evidence.

## Evidence required before a separately authorized connection

Independent Astra High audit of the delivered commit is required first. A future
read-only connection needs explicit user authorization, independently established
Paper TWS/Gateway identity/version and endpoint, exact expected account pin, an
unused nonzero client ID, and evidence TWS Read-Only API is enabled and automatic
binding is disabled. An offline-reviewed collector must establish request issuance,
non-overlap, generation ownership, transport/decoder version and field presence,
loss detection, receipt freshness, error/disconnect handling and retained evidence.
Protobuf dispatch and unsupported real callback patterns must first be audited or
the observation will stay INCOMPLETE. Manual/account-wide order coverage requires
independent evidence beyond an API-order snapshot, without enabling binding.
No such collector, connection authorization, authenticated account evidence or
audit approval is present in this task. No spending was incurred or authorized.
