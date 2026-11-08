# Phase 3A: offline paper order core

This is an offline execution foundation, not an Alpaca connection or a historical
data admission adapter. Only the concrete `MockBroker` is enabled. There is no
network client, credential loader, broker URL, SDK, live mode, account discovery
or automatic fallback. Caller-provided quotes/accounts are authored simulation
inputs, not authenticated market observations. No real-money order is possible
through the supplied implementation. Arbitrary hostile Python/in-process mutation
is not sandboxed by type checks.

## Architecture and data flow

| Component | Responsibility |
| --- | --- |
| Existing backtesting models | Reuse Side, OrderRequest, whole-share/price/money validation and isolated 80-digit Decimal arithmetic |
| Existing Portfolio | Optional explicit account-snapshot bridge and independent accounting tests; no ledger rewrite |
| paper.models | Immutable typed intents, orders, quotes, holdings, account snapshots, USD limits, events and audit entries |
| paper.broker.Broker | Submit/cancel/event-sequence interface for a future reviewed adapter |
| paper.broker.MockBroker | Deterministic in-memory accept/reject, explicit fill generation, cancel acknowledgments and failure injection |
| paper.core.OfflinePaperCore | Serialized idempotent submission, risk reservations, event validation, local kill and audit history |

Flow: explicit fresh account -> local initialization -> explicitly disable initial
Kill Switch -> create intent/key -> validate/reserve -> attempt mock submission ->
consume ordered broker events -> invalidate account on fills -> explicitly supply
new reconciled account before submitting again. No strategy or BacktestEngine is
connected to this path. Phase 2C historical `run`/`run_research` preflight and Phase
2D descriptive RESEARCH_ONLY restrictions remain unchanged.

`AccountState.from_portfolio` reads the existing ledger's snapshot. Its session,
UTC observation time, sequence and buying power are all explicit. It neither
invents settled funds nor applies paper fills to the ledger. Nonzero dividend
receivables are unsupported in this bridge and rejected. There is no second cost
basis, realized/unrealized P&L or corporate-action ledger in the paper package.

## Minimal offline example

```python
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.backtesting.portfolio import Portfolio
from alphaforge.paper import (
    AccountState,
    MockBroker,
    OfflinePaperCore,
    OrderIntent,
    PaperLimits,
    Quote,
)

at = datetime(2026, 11, 9, 15, tzinfo=UTC)  # Explicitly synthetic timestamp.
ledger = Portfolio(Decimal("2000"))
account = AccountState.from_portfolio(
    ledger,
    session=at.date(),
    revision=1,
    through_sequence=0,
    observed_at=at,
    buying_power=Decimal("2000"),
    quotes=(Quote("SPY", Decimal("100"), at),),
)
limits = PaperLimits(
    max_order_notional=Decimal("500"),
    max_position_exposure=Decimal("1000"),
    max_gross_exposure=Decimal("1500"),
    allowed_symbols=("SPY",),
    max_state_age=timedelta(seconds=30),
)
broker = MockBroker()
core = OfflinePaperCore(broker, limits, session_id="authored-example", clock=lambda: at)
core.initialize_fresh(account)
core.set_kill_switch(False)
intent = OrderIntent(OrderRequest("SPY", Side.BUY, 4), Decimal("100"), Decimal("1"))
order = core.submit(intent, "client-key-0001")
partial = broker.fill(order.order_id, 1, Decimal("99"), Decimal("0.25"), at)
core.receive(partial)
core.set_kill_switch(True)  # Does not send any cancellation.
core.cancel(order.order_id)  # Explicit mock-only cancellation of the remaining 3 shares.
audit_json = core.audit_json()  # Caller-owned in-memory export; no file is written.
```

After the partial fill, another submission fails closed until a newer account
snapshot is supplied. The original `ledger` above is deliberately not mutated by
`receive`. Consumers must not present its old cash as post-fill cash. Tests drive
the existing ledger independently with authored fills and assert these results:

| Fill | Shares | Price | Fee | Cumulative shares | Cumulative notional | Cumulative fees |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 99 | 0.25 | 1 | 99 | 0.25 |
| 2 | 2 | 100 | 0.50 | 3 | 299 | 0.75 |
| 3 | 1 | 98 | 0.25 | 4 | 397 | 1 |

Independent expected cash: 2000 - 397 - 1 = **1602**. Fee-inclusive basis: **398**.
Four shares marked at 100 imply unrealized P&L **2**, realized P&L **0** and
equity **2002**. No dividend, split or settlement assumption is added to this path.

## Lifecycle and identities

| Current state | Permitted next state |
| --- | --- |
| CREATED | SUBMITTED or REJECTED |
| SUBMITTED | PARTIALLY_FILLED, FILLED, CANCELED or REJECTED |
| PARTIALLY_FILLED | PARTIALLY_FILLED with strictly increasing cumulative quantity, FILLED or CANCELED |
| FILLED / CANCELED / REJECTED | None |

CREATED and every risk outcome are audited. SUBMITTED means the local attempt has
been reserved/sent, not necessarily acknowledged. The first broker SUBMITTED
event records acknowledgment without reopening the order. Fill fees are incremental;
quantities are cumulative, bounded by the original whole-share request. Exact
event-ID replay is a no-op on financial/order state and is audited. Changed-ID
replays with no quantity progress, changed payload under an existing event ID,
gaps, stale sequence numbers, future/regressing timestamps, unknown orders and
illegal transitions halt new submissions and require reconciliation. There is no
silent buffering, dropping or automatic state repair.

Events must equal the concrete mock's captured journal record and arrive in its
strict global sequence. This is process-local integrity, not vendor authentication.
Late fills after a terminal cancel/reject are not automatically booked: the core
halts for reconciliation. Such races need a richer durable adapter/ledger design
before any external paper broker is enabled.

Client idempotency keys are required nonsecret ASCII identifiers (1-64 characters),
bound to immutable economic intent. Keys are reserved before broker calls; rejected
attempts also retain their key. Same key/same intent returns the latest record,
including after terminal resolution; changed intent raises KEY_CONFLICT. A fresh
decision after a risk rejection needs a new key. IDs are deterministic within an
explicit session namespace. A reentrant process lock serializes core operations;
the mock also serializes journal writes. Concurrent same-key calls make one broker
submission. Ordering of independently concurrent requests depends on arrival order.

## Risk contract

All limits and financial inputs are explicit. Financial API values require Decimal;
floats, strings, booleans, nonfinite, negative, over-precision and unsupported
exponents are rejected. Prices must be exactly representable at six decimals, fee
budgets/actual fees at cents. Other cash/exposure amounts retain up to 24 fractional
digits, with at most 32 coefficient digits and the existing 1e18 absolute bound.
Whole-share quantities are bounded by 1e9, including projected holdings plus buys.
Arithmetic does not inherit caller Decimal context. No rounding repairs an input.

- Account revision, event coverage, cash, unreserved buying power, holdings and
  quotes must be supplied. Holdings/quotes are unique and use the initial five
  US equity/ETF symbols. Buying power cannot exceed cash; no margin is enabled.
- Account and all needed marks must be fresh, aware UTC, nonfuture observations.
  Configured maximum age is positive and at most five minutes. Clock exceptions,
  unknown/naive or regressing time stop submissions; unknown audit time is null.
- A newer account must cover the latest consumed journal sequence; no event may
  remain unconsumed in the mock. Every fill invalidates the old snapshot. Revision
  and sequence are consistency attestations, not proof that supplied balances are
  true or economically reconciled. The offline caller owns that reconciliation.
- Only whole-share **limit orders** are modeled. The buy limit caps execution
  price; the sell limit is a minimum. Each intent includes an explicit total fee
  budget. Actual fills outside those terms/budget or the order notional cap halt.
- Per-order, per-position and gross caps are **absolute USD amounts**, not the
  backtest engine's percentage limits. Per-order checks use max(mark, limit).
  Pending buys reserve remaining shares times limit plus all unspent fee budgets.
  Pending sales reserve shares and fees; they lend no proceeds, sellable bought
  shares or freed exposure capacity to another request.
- Buy exposure includes current holdings and every pending buy using max(mark,
  limit). All symbols must satisfy the position cap. Gross must satisfy its USD
  cap and conservative equity after unspent fees/adverse buy premiums. Favorable
  prices or anticipated sale proceeds are not credited. This can reject feasible
  orders deliberately. Checks precede broker acceptance, under the process lock.
- Sales may reduce passive USD-cap breaches without fully curing them. They still
  require allowed symbols, fresh state, per-order cap, reserved shares and upfront
  fee buying power. They cannot add long exposure; no automatic liquidation occurs.

The account contract assumes no external orders/funding changes and unreserved
cash/buying power before this core's local reservations. A future adapter must
normalize vendor-held reservations and settled funds; passing already-reserved
vendor buying power unchanged could double-reserve it. No implicit capital,
position, current mark, market session, liquidity or settlement policy is supplied.

## Kill Switch, failures and recovery

Starts **enabled**. Explicit fresh initialization and disabling it are required.
While enabled, new requests are locally REJECTED; replaying an old key sends
nothing. Existing orders remain open and their fills must still be processed.
An explicit mock cancel is permitted while killed or after account invalidation,
once prior events are consumed. Enabling the switch sends no cancel command and
never claims broker-side cancellation. If a cancel response is lost, the order
remains locally unresolved and the core halts rather than claiming success.

Definite mock rejection is terminal. Any exception around submission/cancellation
means **unknown outcome**: retain the identity and open reservation, enable the
Kill Switch, invalidate account state and fence further submissions. No automatic
transport retry occurs. Later event replay does not automatically clear this fence.
KeyboardInterrupt/SystemExit during either transport operation are propagated only
after that in-memory fence is set. Abrupt process death still has no durable fence.
Fill snapshots are invalidated before the event sequence advances. An interruption
during event-state/audit commit fences the core rather than exposing old balances.
Clock/protocol failures likewise require recovery. Exception payloads and generic
broker text are not logged; audit reasons are fixed codes. Do not put credentials
in IDs/keys. Audit entries include intent, limits, snapshots, event identity/time,
state, quantity/notional/fees and decision codes; JSON emits financial values as
strings. Audit export is not a completion/authentication manifest.

**No durable storage or restore/reconcile API is implemented.** Audit, keys,
reservations and mock orders disappear with the process. Reattaching a new core
to an already attached mock is refused. A new object starts killed/uninitialized;
explicit `initialize_fresh` is only for a NEW isolated experiment, never restart
recovery. A newly created mock has no memory of previously accepted keys: explicit
fresh sessions can accept the same key again. Session namespaces must not be reused
as a substitute for persisted identities. There is no crash-safe exactly-once,
cross-process idempotency, durable audit guarantee or broker-side recovery claim.

## Future adapter and Phase 3B entry criteria

Broker describes normalized submit/cancel results and a journal sequence. Phase
3A rejects substitutes/subclasses instead of treating a mode label as permission.
A future Alpaca Paper adapter is **planned, not implemented or enabled**. Before
changing that boundary, require separate approval and independent review covering:

1. Independent Astra review of the state/risk/identity/failure cases in Phase 3A.
2. Durable order/key/event journal and atomic reservation/attempt recording;
   reconciliation of uncertain submissions, partial/cancel races and late fills.
3. Authenticated account/open-order/fill reconciliation, stable vendor client-ID
   mapping, fresh quotes, settlement/buying-power semantics and external changes.
4. Explicit paper-only endpoint/account isolation, no live fallback, scoped
   credentials/redaction and Kill Switch acknowledgment/cancellation semantics.
5. Broker API compatibility, timeout/rate-limit/reconnect behavior and separate
   reviewed ledger integration. Never silently reject or lose an actual broker fill.

Those criteria do not authorize any endpoint or credential access in Phase 3A.
Markets/auctions, routing, market orders, TIF/expiry, shorting, fractional shares,
taxes, corporate actions, real fees/slippage/liquidity, funding, durable persistence
and automatic restarts remain unsupported. No financial performance claim is made.
