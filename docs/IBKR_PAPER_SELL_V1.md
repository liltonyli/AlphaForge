# IBKR Paper SELL V1.0

**Historical V1.0 specification.** V1.1 blocks operational claims for the consumed
first SELL. The V1.0 acceptance procedure below is historical. See the
[SELL V1.1 recovery decision and compatibility contract](IBKR_PAPER_SELL_V11.md).


**This delivery is NO-GO for a broker connection or order.** The first Paper BUY on November 24, 2026 has a Broker Trade Confirmation for one SPY share at USD 718.33. The local successor remains `POTENTIALLY_SENT / UNKNOWN`, with its cash and fee reservations retained. The evidence labels are `BROKER_EXECUTION_CONFIRMED`, `LOCAL_NATIVE_RECONCILIATION_INCOMPLETE` and `SELL_AUTHORIZED = false`. The delivery exercised synthetic peers only.

A future owner-supervised attempt requires a reviewed deployment, the original evidence pins, a current Paper account, matching native position, complete order and position snapshots, the personal-account premises below and a new terminal approval. An inability to establish any of these leaves the decision at NO-GO. External confirmation and a reconciliation report, including MATCHED, carry no order authority.

## Historical binding and custody

The fixed private SELL directory accepts a byte-preserving copy named `AlphaForge_First_Paper_BUY.xml` and a quiescent, complete database copy named `preserved-buy.sqlite3`. Supply the SHA-256 for each from the independently checked evidence. The application reads both as regular, single-link, owner-only files and deserializes the copied database into SQLite memory. The live BUY directory is outside the SELL workflow. The Owner must verify custody, absence of sidecar or rollback dependencies, completeness of the historical copy, and synchronized New York statement/local clock assumptions.

The parser checks the TCF statement, account, unique execution-level row, direction, API flag, date, native conId, symbol, quantity, USD price, commission and currency. It preserves the Broker ExecID, orderID and brokerageOrderID in the private link. The full order reference and account join the two sources. Broker statement identifiers and the API order number belong to distinct namespaces. The reader replays the local successor, matches its approved review to its send declaration, and uses the pinned official SDK to reconstruct the complete outbound BUY frame. The Flex execution second must be compatible with that write window. Changed native evidence, another report format, conflicting rows or a correction require a new review. The historical commission stays in its original sign convention. The SELL native journal receives only observations from the new session.

## Current account and execution contract

- The only native order is one SPY / STK / USD share, conId 756733, routed SMART with primary exchange ARCA. The Owner enters a fresh minimum USD limit and a positive fee allowance. The order is SELL, LMT, DAY, outsideRth=false, transmit=true. There is no automatic change, cancellation or replacement.
- The local socket endpoint is fixed to Paper TWS on 127.0.0.1 port 7497. Single managed account equality, SDK handshake, an exclusive cooperative client lease and a fresh order ID greater than the historical API order ID bind the session. Account prefix and TCP endpoint require the Owner's independent verification of the Paper login and account.
- The same owned connection requests positions, all open orders, USD AvailableFunds, contract details/minTick and a live bid/ask. Callback pairs and read windows must follow the completed corresponding requests. The initial position stream must contain exactly the single expected position with quantity one. V1 stops on any other holding, open order, duplicate or unexplained activity. A position callback can omit routing fields. Contract details must independently identify the exact routed contract. Position updates stay active through dispatch.
- The Owner inspects TWS, all other API clients, mobile/manual orders, other local commitments and pending activity. They explicitly attest sole operation, uninterrupted custody of the share since the BUY, and absence of hidden claims through physical handoff. They enter the total of all other reserved or uncertain shares. Sellable shares equal the observed position less those claims. Any positive occupation leaves less than one available. Unknown inventory, another operator or an inability to exclude new external instructions blocks the attempt. The all-open snapshot and local client lease cannot lock other clients or the Broker.
- Risk uses the existing projection. Maximum order notional is USD 2,000. The minimum limit must respect the native tick and be at least 99% of the current bid. Sale proceeds contribute zero funding capacity. AvailableFunds is reduced by the full original BUY cash and fee holds before testing the new fee allowance. These observations do not establish settlement or an upper bound on future fees.
- XNYS regular sessions include holiday and early-close handling. Live market-data type, a positive uncrossed bid/ask, a 30-second maximum quote age measured conservatively from acquisition start, and short wall/monotonic deadlines guard dispatch. Missing quotes and inactive data entitlement stop the attempt.
- The fixed SELL database claims one share before opening a socket. A new UUID session and order reference, terminal-reviewed terms, exact encoded payload, evidence hashes, account/client/lease and source/deployment identity are bound together. Terminal input for the connection/premises is separate from the exact final `APPROVE PAPER SELL <review digest>` phrase. The final review window is at most 20 seconds and the consumed approval lasts at most ten seconds, subject to earlier evidence/session expiry.
- Durable events preserve the entire admission callback/Wire prefix before consent and record the approval before the send declaration. Declaration consumes the attempt before SDK handoff. At each physical send, including continuation of a short write, the issuer verifies source and original file pins, lease, approval, time, Stop and reader/socket state under the transport I/O lock. An unprocessed packet, buffered byte, readable descriptor or EOF blocks the next write. Another process elsewhere at the Broker can act after any local check. The explicit personal-account premises cover that remaining race.
- Stop fences pending writes. A winning bounded write can already have handed off bytes. Ctrl-C interrupts the foreground Owner process. No stop operation recalls or cancels a broker order. Every existing attempt, including a pre-declaration crash, permanently blocks a new attempt under V1.

## Recovery and interpretation

| Local observation | Interpretation |
| --- | --- |
| Claim or approval, no declaration | NOT_SENT. Preserve the attempt for inspection. |
| Declaration with zero, partial, full or unrecorded write | POTENTIALLY_SENT. Preserve exactly one share and the fee allowance. A returned write alone leaves the Broker result UNKNOWN. |
| Submitted / PreSubmitted | OPEN/PENDING. An open DAY order can outlive this connection. |
| Partial executions | PARTIAL, with the complete original reservation retained. |
| Complete observed quantity, missing fee | FILLED_FEES_PENDING. A late report received within the observation window can complete the observed set. |
| Exact observed executions and fees | FILLED_OBSERVED. This covers the bounded observation interval. Settlement, final fees and release require separate evidence and authority. |
| Contradictory identity, prices, status progression, fee, correction or invalid native source | CONFLICT. Preserve all sources and inspect with the Owner. |

The local observer runs up to ten seconds after handoff. It retains native packet bytes as decoded packets arrive, and the final record preserves raw callback envelopes and wire evidence. With a known permId it also writes the existing `NativeEvidenceJournal` and invokes its reconciliation. Duplicate ExecIDs count once. Corrections are quarantined. A process killed between physical I/O and durable observation can lack a write receipt or native callbacks. The durable declaration remains the recovery fence. A fill or fee arriving after disconnect needs separately authorized observation. V1 never reconnects.

## Deployment and future Owner acceptance

1. Owner reviews this PR, independent audit, exact HEAD, CI and protected source inventory. Merging and deployment are separate Owner decisions. Use a clean verified checkout, locked dependencies, isolated macOS Python 3.12.16, protobuf 7.36.2 and the pinned official 1052.1 SDK at the existing SDK location. Retain the historical deployment separately because new source pins change with this release.
2. Run the default offline description. It reads repository sources only and prints the deployment's source digest.

   ```sh
   .venv/bin/python -I tools/ibkr_paper_sell_once.py --describe
   ```

3. For a separately authorized future attempt, the fixed destination under the OS account home is `Library/Application Support/AlphaForge/PaperSellV1/` (0700). It must initially contain only the two private originals named above (0600). Preserve every existing SELL attempt. Never remove a slot, lease, journal or evidence file to make the check pass. A missing or inconsistent original, checksum, custody premise or current reservation inventory is a blocker.
4. Obtain separate authorization for the Paper connection and the one SELL. Inspect Paper TWS/account, scope and API write setting manually. Establish sole operation and current share/order/fee capacity. Existing current market-data entitlement is required. The launcher makes no setting changes or subscription purchases.
5. **Future command only, outside this delivery.** From a controlling foreground terminal the Owner supplies the three reviewed hashes. The account/client are bound from the verified historical link. The Owner supplies fresh order terms, inspects each premise, then approves the exact order only on the fresh acquisition.

   ```sh
   .venv/bin/python -I tools/ibkr_paper_sell_once.py --execute-once \
     --approved-source-sha256 <reviewed-source-sha256> \
     --original-xml-sha256 <previously-verified-original-xml-sha256> \
     --preserved-buy-sha256 <previously-verified-quiescent-copy-sha256>
   ```

6. Keep the entire private SELL directory, including its database and any native journal. After the session is quiescent, `--inspect-state` takes a shared nonblocking lock, verifies the journal/checkpoint and approved physical frame, and returns the recorded lifecycle, transmission fence and outbound byte count. If any result is uncertain, retain both BUY and SELL evidence and reservations. Authorize any later broker observation separately. The software offers no resume, retry, auto-sell or release operation.

## Offline reproduction

The socket-denied verifier exercises the official SDK over a fictional in-memory peer, including outgoing byte inspection. Portable risk, calendar and durability cases run in the normal Linux test suite. The pinned macOS SDK cases require the opt-in verifier. The [independent audit and verification record](IBKR_PAPER_SELL_AUDIT.md) identifies the tested source and observed results.

```sh
.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source "$HOME/Applications/TWS API 1052.01/source/pythonclient" \
  tests/test_ibkr_paper_sell.py tests/test_ibkr_paper_sell_wire.py \
  tests/test_ibkr_paper_sell_inspection.py
.venv/bin/python dashboard/scripts/check_protected.py
```
