# IBKR Real Paper BUY V1

This is an independently gated execution candidate, default disabled. Software
verification never authorizes a real connection or Paper order. No Live account,
SELL, automatic repeat, order modification/cancellation, paid data subscription,
TWS setting change, or GitHub merge is part of this delivery.

## Scope and boundaries

One owner, one Paper TWS account, one canonical durable slot, one integer share,
SPY/QQQ/NVDA/AMD/MSFT only, native STK/USD/SMART, explicit LMT/DAY with
outsideRth=false and transmit=true. The owner specifies limit, fee planning
reserve and maximum experiment budget <= USD 2,000. Development spending is
separate and remains unauthorized.

The separately reviewed contract and its limitations are in
[IBKR_PAPER_BUY_FINANCIAL_V1.md](IBKR_PAPER_BUY_FINANCIAL_V1.md). Financial PR #75
must be independently accepted before execution integration is accepted. The
Astra/high financial review accepted exact pure-function bytes; it did not grant
connection or order authority. Original D2/D4 remain INDETERMINATE. The maximum
budget includes retained commitments; future/corrected fees are not guaranteed.
If an absolute fee cap is required, this software must not be activated.

Existing account_positions and read-only Gate/allowlists remain unchanged. The
only shared SDK change makes its existing six-frame limit a class default; the
separate BUY subclass has twelve frames and a closed method/message allowlist.
It reuses official 1052.1 encoders, reader and decoder, FramedConnection, local
client lease, CallbackBridge capture/replay, StateStore, DispatchControl,
NativeEvidenceJournal and native reconciliation. No new socket protocol, broker
ledger, fill decoder or automatic recovery engine is introduced.

## Concrete admission and execution

The owner explicitly selects the reviewed source SHA and personally confirms
Paper TWS/account, separately approved manual Read-Only API setting change, and
the limited financial premises at a controlling terminal. DU/DUR account syntax,
7497 and managedAccounts equality support binding; they do not cryptographically
authenticate Paper. The current owner TWS inspection is an explicit premise.
This is trusted local single-owner Python, not containment of hostile Python or
an owner who edits/deletes evidence. No invented independent human identity is
required. Independent model review is technical acceptance, not human approval.

The runtime obtains an exact completed account summary for SettledCash,
TotalCashValue, AvailableFunds and BuyingPower in USD; empty positions and
reqAllOpenOrders; matching contract details/minTick; and bid/ask with live market
feed type. Existing live-data entitlement is necessary; frozen/delayed/unavailable
quotes stop. Market data is a short streaming request with regulatorySnapshot=false,
then canceled. No subscription purchase is offered or attempted. Each response
must follow its matching completed request in retained wire acquisition order.
Late positions/open orders stop the attempt. The all-open-orders API snapshot is
not proof of all manual, other-user, unpublished or future activity.

The review binds full proposal, native contract, account/client/session/lease,
source/deployment digest, allocated nextValidId, financial evidence and quote.
All observed order IDs must be lower than the chosen ID. There is no new-ID retry.
The final terminal displays exact content and requires its exact digest phrase.
There is a twenty-second input window. Approval then lasts at most ten seconds,
clipped to financial expiry and quote expiry; bid and ask use the older acquired
time, with a thirty-second quote limit. Financial acquisition start and premises
must remain within sixty seconds. This is receipt freshness, not proof that the
broker's cached balance is current; the owner must inspect current TWS balances.

Exact SDK objects come from the proposal, and the outgoing protobuf payload must
match its precomputed bytes. The declared send and reservations commit before
SDK handoff. Source, binding, lease, Kill Switch and both clocks are rechecked at
each physical placeOrder write. Stop and handoff share DispatchControl arbitration;
Stop after an admitted/partial write cannot recall bytes and retains uncertainty.
Ctrl-C stops the owner process; an abrupt process termination leaves durable
recovery-only state. Neither stop means broker cancellation.

## Durable state, evidence and recovery

`slot.sqlite3` is fixed under the OS account home (not environment HOME):
`~/Library/Application Support/AlphaForge/PaperBuyV1/`. Any existing slot refuses
new execution across worktrees/client IDs. The SQLite journal records exact
proposal, review/approval, principal/fee reservations, order ID and send declaration.
The checkpoint must replay exactly from journal transitions. Cross-system
SQLite/socket atomicity is not claimed.

Transmission is NOT_SENT until declaration and permanently POTENTIALLY_SENT
thereafter. Broker acknowledgment is a separate observed boolean. An unacknowledged
socket return is UNKNOWN. Lifecycle reports distinguish OPEN/PENDING, PARTIAL,
FILLED_FEES_PENDING, FILLED_OBSERVED, REJECTED_OR_CANCELLED and CONFLICT. Submitted
never means filled. FILLED_OBSERVED means matched observed executions/fees, not
fee finality, settlement, reservation release or transaction closure. A fee or
price budget breach is CONFLICT. No status automatically releases either reserve.

Original callback sources and wire records, including fixed failure diagnostics,
are retained in the existing durable journal. Native classic token evidence and
protobuf/classic correspondence are reused. Close/reader/pending-ingress failures
are retained before the final result. A known permId enables the separate native
journal and existing reconciliation; absent/conflicting identity stays uncertain.
No hidden completed-history claim or fee-finality assertion is supplied.

`tools/ibkr_paper_buy_once.py --inspect-state` inspects the canonical slot offline;
its `recover_slot(path)` verifies the existing SQLite journal/checkpoint and returns
fenced data only. It has no send/resume/rearm API. Native late fee information
requires separately authorized observation and the existing native journal tools;
V1 does not automatically reconnect. MATCHED or FILLED_OBSERVED grants no SELL.
Never delete, reset, rename away or recreate the canonical slot to bypass unknown
state. Even NOT_SENT interruption needs owner inspection and explicit retirement
of that historical attempt before any future version/new attempt; no retirement
or repeat capability is added here.

## First real owner operation plan (not authorized now)

1. Independently accept the financial PR, execution PR and exact CI/audit result;
   merge only by the owner. Prepare a clean, reviewed source checkout and locked
   Python 3.12.16 dependencies plus pinned official SDK source. No automatic install.
2. Obtain separate owner approval to enable TWS execution API manually. Inspect
   actual Paper login/account, no other users/API clients/manual orders, empty
   positions/orders, current all-USD settled cash, no borrowing/FX/pending debits,
   and available existing live quotation entitlement. Do not use Live TWS.
3. Prepare the fixed owner-only directory (0700) outside Git and a private proposal
   JSON (0600 in a 0700 directory). Preserve all historical state; an existing slot
   is a recovery blocker, not a file to delete. Verify no client lease conflict.
4. Run the offline command below and compare its source digest to the reviewed
   checkout. Inspect the selected contract conId/primary exchange, one share,
   limit, positive fee reserve and full experiment budget. Values are not defaults.
5. Only after separate explicit authorization for one connection and one BUY,
   run the execute command personally in a foreground terminal. Confirm the
   connection/premises and review the fresh observation. Enter the exact per-order
   phrase only if all facts remain true; otherwise stop. Expiry stops, never retries.
6. Retain slot/native databases and original evidence. An open limit order remains
   OPEN/PENDING and can outlive the local ten-second observation window. Inspect it
   in TWS; canceling it manually is a separate owner action, not software success.
   Unknown/partial/fee-pending/conflicting outcomes retain reservations and block
   further execution. Separately authorize any later observations. No SELL follows.

Offline (no Broker or terminal interaction):

```sh
uv sync --locked
.venv/bin/python -I tools/ibkr_paper_buy_once.py --describe
```

Future owner command only; **do not run during this development delivery**:

```sh
.venv/bin/python -I tools/ibkr_paper_buy_once.py --execute \
  --approved-source-sha256 <reviewed-source-sha256> \
  --proposal <absolute-private-proposal.json> \
  --sdk-source <approved-1052.01-pythonclient-directory>
```

Proposal shape (fictional placeholders; no valid real proposal is delivered):

```json
{
  "account": "DU_REPLACE_FROM_OWNER_TWS",
  "client_id": 103,
  "contract": {
    "con_id": 0, "symbol": "SPY", "security_type": "STK", "currency": "USD",
    "exchange": "SMART", "primary_exchange": "ARCA", "multiplier": ""
  },
  "quantity": 1,
  "limit": "REPLACE", "fee_budget": "REPLACE", "maximum_risk": "REPLACE"
}
```

## Verification

All fixtures are explicitly synthetic. The opt-in verifier stages unchanged
pinned SDK sources and installs a Python audit hook rejecting all real socket
operations. Tests substitute only the TTY and FakeSocket in the actual orchestration;
production has no test-mode CLI or JSON activation. The complete flow exercises
actual encoder bytes and native callback/SQLite integration, including >10 seconds
of acquisition. Ordinary pytest skips SDK-dependent tests when the opt-in fixture
is absent; those skips are not claimed as SDK passes.

```sh
.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source <approved-1052.01-pythonclient-directory> \
  tests/test_ibkr_paper_buy_financial.py tests/test_ibkr_paper_buy.py \
  tests/test_ibkr_paper_buy_wire.py
uv run ruff check .
uv run ruff format --check .
```

Exact final verification, directed execution audit scope and remaining blockers
are recorded in PROGRESS and the separate execution audit. No real account,
real fee applicability, deployment, connection or fill is established by tests.
