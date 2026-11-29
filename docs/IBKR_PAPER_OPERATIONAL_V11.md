# Supervised IBKR Paper BUY pilot

**Actual enrollment, Paper execution and final acceptance remain NO-GO.**
The Owner accepted a limited-coverage policy and authorized engineering. The
pilot requires an independently authenticated current cutoff and separate
one-time Owner authorizations for the real operations. The execution user
cannot select a trusted reviewer on the command line.
See the [release checklist](IBKR_PAPER_V1_ACCEPTANCE.md#release-checklist) and
the [one-BUY cutoff proposal](ADR_IBKR_PAPER_PROSPECTIVE_ACCEPTANCE.md).

The foreground design is scoped to one SPY share, conId 756733, LMT/DAY in XNYS regular hours. The supported installation is one reviewed checkout and Python installation, one macOS user and one personal Paper TWS login on IPv4 loopback port 7497. The enrolled account and client ID come from the canonical historical journals. A monitored, broker-connected acceptance has yet to take place.

## Offline preparation and enrollment

With no arguments, the isolated launcher reports DISABLED and its repository source fingerprint. This mode reads only the checkout. The official SDK has its own 235-file manifest. Keep Python 3.12.16, protobuf 7.36.2, the locked project dependencies, the reviewed interpreter executable and venv under exclusive custody.

```sh
.venv/bin/python -B -I tools/ibkr_paper_operational.py
```

### Preparing the private review packet

Before starting a timed observation, choose an independent reviewer and
separately authorize the deployment administrator to install that reviewer's
OpenSSH Ed25519 **public** key at
`/private/etc/alphaforge-paper-pilot/reviewer.pub`. The execution user must
have no write, replacement or permission-changing access to the key or its
ancestors. The reviewer keeps the signing key under independent control.
The repository, deployment and operational CLI contain no signing key.

1. On a separately authorized offline review, put the four independently
   retained lowercase SHA-256 values in a private mode-0600 JSON object
   named `pins.json`, with keys `buy_journal`, `buy_confirmation`,
   `sell_journal`, `sell_confirmation`. Its mode-0700 parent is outside Git,
   the operational custody trees and the packet. With the reviewed interpreter
   run `tools/ibkr_paper_pilot_review.py --review-bindings /private/path/pins.json --approved-source-sha256 <reviewed-fingerprint>`.
   It replays the locked history offline and creates a new private
   `result.json` beside the pins, in a uniquely named directory. It contains
   account, client, source, deployment, history, register and retained claims.
   The reviewer compares these with independent records before signing.
2. Copy the [blank receipt](ibkr_paper_pilot_receipt.template.json) outside
   Git. Prepare the known issuer inventory and view mappings in advance.
   Choose a single 32-character lowercase hexadecimal pilot ID and the exact
   one-share limit, fee allowance and trial ceiling as USD decimal strings.
   Compute `reviewer_key_sha256` over the ASCII algorithm, one space and the
   public key's base64 blob, excluding comments and newline. Fill in the
   binding values from step 1. Keep private captures, pins and identifiers off Git.
3. When authorized to observe, run `tools/ibkr_paper_pilot_review.py --observation-clock`
   on the deployment Mac before the first current observation and at the end
   of collection. Copy the complete checkpoints into `times.first` and
   `times.last`. Use canonical UTC ISO timestamps with `+00:00`. Set expiry
   at or before first observation plus 15 minutes. The same boot, continuous
   custody and the shorter quote and approval deadlines apply through send.
   Record the actual broker source time/zone where visible. A host clock
   reading supplies the local observation time.
4. Capture the exact account, filters, all working states and pages, source
   users and clients, number of orders, positions, both USD cash figures and
   activity since the first checkpoint. Give every known writer a unique
   `issuer` and map it to an inspected view or a documented exclusion.
   Include manual TWS, web, mobile, API clients, scheduled and untransmitted
   local instructions. For an API writer record its numeric client ID.
   Record `EXCLUSIVE_OWNER` or `CONTROLLED_DISABLED` as observed. An unused
   category can be documented as `NO_CONFIGURED_ISSUER` with its evidence
   of exclusion and no invented client ID.
   A working view can be `TWS_ACTIVITY`, `CLIENT_PORTAL` or `BROKER_EXPORT`.
   Use `ALL` or an explicit list for user and client filters, `ALL` for
   instruments and `ALL_WORKING_HELD_CONDITIONAL_ATTACHED` for order states.
   A source exclusion requires evidence for
   `CANNOT_CONTRIBUTE_OUTSTANDING_OR_FUTURE_INSTRUCTIONS`. Store each private
   original under its actual filename and list its SHA-256 in `originals`.
   One genuine broker export may support several findings. Retain the Owner
   attestation separately from broker evidence. Record each actual count.
5. Reconcile the inventories, balances, activity and any handoff between
   the broker activity cutoff and the last checkpoint. The Owner records
   `ALL_KNOWN_ISSUERS_INVENTORIED_NO_UNEXPLAINED_ACTIVITY`,
   `CONTINUOUS_EXCLUSIVE_CUSTODY_NO_ACTIVITY` for the handoff, and
   `EXCLUSIVE_FROM_FIRST_OBSERVATION_THROUGH_SESSION_CLOSE` only when true.
   Keep account-wide `UNVERIFIED` with
   `ACCEPT_ONE_BUY_WITH_ACCOUNT_WIDE_WORKING_ORDER_COVERAGE_UNVERIFIED` for
   limited coverage. The strict case requires `VERIFIED`, the independent
   `broker_scope_original`, the ID of the all-user/all-client `view`, its
   precise `instant`, and `ACCEPT_ONE_BUY_AT_VERIFIED_INSTANT`.
6. The reviewer examines the originals and their scope. A passing review
   records `APPROVE_ONE_BUY`, `EACH_KNOWN_SOURCE_ACCOUNTED_FOR` and
   `NO_UNEXPLAINED_OBLIGATION_OR_ACTIVITY` in the corresponding review fields.
   Sign the exact finished bytes of `receipt.json` using OpenSSH
   `ssh-keygen -Y sign` with namespace `alphaforge-paper-pilot-cutoff-v1`.
   Place the detached signature as `receipt.sig` with `receipt.json` and
   exactly the listed originals in one private 0700 directory. Files are
   execution-user-owned 0400 or 0600. The packet size limit for originals is
   32 MiB total. Supply its canonical absolute path as `--cutoff-packet`.
   Optionally add `--check-packet /private/path/packet` to step 1 to verify
   the completed packet offline without enrollment or a claim. A signature
   authenticates the reviewer's findings. Interpreting the original pages,
   filters and broker coverage remains the reviewer's responsibility.

### Enrollment

Offline enrollment uses `--enroll-history`, `--cutoff-packet`, the independently reviewed `--approved-source-sha256`, and all four independently retained pins (`--buy-journal-sha256`, `--buy-confirmation-sha256`, `--sell-journal-sha256`, `--sell-confirmation-sha256`). Obtain separate Owner consent. Review all displayed historical claims, exact account, cutoff grade and pilot terms on the controlling terminal. The enrollment action disables Python sockets and has no connection or trading permission.

* In the existing PaperBuyV1 and PaperSellV1 slots the verifier holds shared nonblocking locks, opens the originals read-only, compares the canonical BUY to its preserved copy, and replays SQLite bytes in memory. It verifies the retired BUY failure, both successor SDK writes, acquisition callbacks, the SELL closure/transfer and its Enrollment receipt, and the retained post-send conflict. Both independent first-trade TCFs must match their respective account, order references, terms and times. The detached SELL finding retains MATCHED alongside local CONFLICT. The operational header also retains the prior identities and exact cash, fee and lot claims. SDK replay at the original approval cutoff verifies the historical native funds, quote, source digest, capacity, planned debit and expiry. The original BUY financial evidence hash remains bound to the pinned journal. The issuer did not persist every input timestamp to that composite hash, so independent recomputation of that hash is unavailable.
* Enrollment creates PaperOperationalV11 and PaperOperationalV11Enrollment in the fixed AlphaForge Application Support directory, plus AlphaForgePaperV11Custody alongside that application directory. These three private paths bind one register, the checkout, executable, account and legacy evidence. A different root, client ID or session cannot select a second register. New events advance both independent watermark directories before the SQLite commit. Preserve all three directories and verify independent backups. Restoring the application data directory alone leaves a newer custody watermark visible. A torn update freezes reopening.
* Reopening replays the register, verifies both watermarks, archive hashes and historical evidence. Incomplete enrollment, unknown activity, a mismatched pin, missing receipt or evidence of rollback requires a separate investigation. Keep previous binaries and all original evidence in private custody. The historical real-order transports in this checkout are retired.

## Funding and inventory

| Item | Admission treatment |
| --- | --- |
| Paper Functional Acceptance | The BUY needs fresh USD AvailableFunds and TotalCashValue. Observed planning capacity is their minimum capped at USD 2,000 and reduced by retained obligations. The exact terms must also fit the independently reviewed pilot ceiling. |
| Strict Financial Validation | SettledCash, settlement and financing remain unverified. AvailableFunds can include margin. TotalCashValue can include unsettled cash. Neither establishes strictly settled purchasing capacity. |
| Historical holds | Count the declared BUY principal and fee reserve, the original SELL fee reserve, and its successor fee reserve separately. The successor's one-share reservation remains attached to the independently matched historical lot. The new register starts flat. |
| Further orders | The first operational claim spends the account's single pilot attempt before connection. A fresh receipt, new reference, restart, unused cash or completed archive confers no second attempt. |
| Cash proceeds and charges | Sale proceeds and differences between reserved and charged fees provide zero new budget. The exact statement commission and the fee allowance serve different purposes. Broker balances are sampled afresh for each order. |

For opening holds H, limit L and fee allowance B, require L + B to fit the
remaining capacity and the approved trial ceiling. Fees can be revised later.
A successfully reconciled BUY leaves one share in the account. Liquidation
would require a separate decision outside this pilot.

## One separately authorized foreground session

The Owner must first authorize the particular connection and proposed order, verify the Paper login, exact account, TWS API write setting and loopback port, ensure sole custody across manual/mobile/other API clients and older binaries, synchronize the Mac clock, and review current balances, obligations, positions and all orders. Any uncertainty stops the session. Keep a current independent record of the register head outside the Mac when assessing backups or suspected rollback.

The separately authorized session uses `--execute-paper-once`, the reviewed
packet, the enrolled source fingerprint and the precise BUY limit and fee
allowance. The production endpoint, account, client, SDK and register are
fixed. The SDK is staged before allocating a fresh session and reference.
The foreground connection consent binds the signed cutoff to its claim. The
second, expiring consent binds that cutoff, the encoded order, the fresh
snapshot and the risk calculation. Neither a historical MATCHED finding nor
an earlier consent permits an order.

The issuer syncs the independent declaration marker and commits UNKNOWN before handing the order to the SDK. It rechecks the Stop, approval deadline, current ingress, register, attempt, history and archive evidence at the physical send. A short write ends this attempt after the first partial send. A zero write, failed connection, process interruption, missing terminal status, executions or commission leaves the claim frozen. Ctrl-C, SIGTERM and SIGHUP interrupt the foreground launcher. Stop cannot recall bytes already handed off. No automatic retry, cancellation, administrative reset or operational retirement is provided.

An archive requires the full approved wire frame, independently consistent Filled status and executions, matching identities and associated fees. An unexpected native callback shape fails closed. The observation window is bounded. A new position advisory can corroborate inventory but cannot complete an order. SQLite and the broker cannot commit atomically. An earlier complete local history restored together, a second operating-system identity/computer or an external client racing the final observation remains outside the single-Mac custody guarantee.

## Offline verification

Use the approved SDK installation and a real controlling PTY for the synthetic launcher. The macOS network-denial sandbox and Python audit hook block real sockets.

```sh
sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  .venv/bin/python -B -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source "$HOME/Applications/TWS API 1052.01/source/pythonclient" \
  tests/test_ibkr_paper_operational.py tests/test_ibkr_reusable_execution.py
```

## Independent review and release disposition

A separate Astra High thread audited the account custody and socket boundaries. The review found gaps in detecting unaccounted historical wire operations, binding an approved BUY to its historical cash/quote snapshot, checking the current declaration and directory contents before sending, and excluding the legacy real socket path. The revisions also covered terminal Stop signals, historical lock replacement, exact arithmetic under caller Decimal precision, expected position advisories and rollback of the application data tree.

The final review of `181e933c4df08de7b8750c3ecc0ee356835d4a57` independently ran all 22 operational cases under OS and Python network denial using the pinned SDK, including six fresh TTY confirmations across three launcher calls. All passed in 20.01 seconds. Python reported one forkpty deprecation warning in the test harness. The reviewer approved offline PR handoff and conditional future single-order Paper Functional Acceptance under the custody and authorization conditions above. Production enrollment and execution remain pending Owner authorization. The independently reviewed source inventory is `e54c0b229e8bff77239599196f35dd71467d8fbcc8d780423a11d83f5ffc0cd1`.
