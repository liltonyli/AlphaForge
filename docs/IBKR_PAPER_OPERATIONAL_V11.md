# Reusable IBKR Paper operational admission V1.1

**Current release status is NO-GO.** The operational launcher hard-refuses both
`--enroll-history` and `--execute-paper-once` before custody or socket access.
There is no user or CLI enable override. The guard changes the source
fingerprint. The enrollment and execution designs below require a future,
independently reviewed evidence intake and separate one-time Owner authorization.
See the [release checklist](IBKR_PAPER_V1_ACCEPTANCE.md#release-checklist) and
the [one-BUY cutoff proposal](ADR_IBKR_PAPER_PROSPECTIVE_ACCEPTANCE.md).

The foreground design is scoped to one SPY share, conId 756733, LMT/DAY in XNYS regular hours. The supported installation is one reviewed checkout and Python installation, one macOS user and one personal Paper TWS login on IPv4 loopback port 7497. The enrolled account and client ID come from the canonical historical journals. A monitored, broker-connected acceptance has yet to take place.

## Offline preparation and enrollment

With no arguments, the isolated launcher reports DISABLED and its repository source fingerprint. This mode reads only the checkout. The official SDK has its own 235-file manifest. Keep Python 3.12.16, protobuf 7.36.2, the locked project dependencies, the reviewed interpreter executable and venv under exclusive custody.

```sh
.venv/bin/python -B -I tools/ibkr_paper_operational.py
```

The offline enrollment design uses `--enroll-history`, the independently reviewed `--approved-source-sha256`, and all four independently retained pins (`--buy-journal-sha256`, `--buy-confirmation-sha256`, `--sell-journal-sha256`, `--sell-confirmation-sha256`). Obtain the pins from prior inspection or independent Owner custody. Merely hashing today's candidates establishes internal consistency. Review all displayed historical claims and the exact account on the controlling terminal. The enrollment action disables Python sockets and has no connection or trading permission.

* In the existing PaperBuyV1 and PaperSellV1 slots the verifier holds shared nonblocking locks, opens the originals read-only, compares the canonical BUY to its preserved copy, and replays SQLite bytes in memory. It verifies the retired BUY failure, both successor SDK writes, acquisition callbacks, the SELL closure/transfer and its Enrollment receipt, and the retained post-send conflict. Both independent first-trade TCFs must match their respective account, order references, terms and times. The detached SELL finding retains MATCHED alongside local CONFLICT. The operational header also retains the prior identities and exact cash, fee and lot claims. SDK replay at the original approval cutoff verifies the historical native funds, quote, source digest, capacity, planned debit and expiry. The original BUY financial evidence hash remains bound to the pinned journal. The issuer did not persist every input timestamp to that composite hash, so independent recomputation of that hash is unavailable.
* Enrollment creates PaperOperationalV11 and PaperOperationalV11Enrollment in the fixed AlphaForge Application Support directory, plus AlphaForgePaperV11Custody alongside that application directory. These three private paths bind one register, the checkout, executable, account and legacy evidence. A different root, client ID or session cannot select a second register. New events advance both independent watermark directories before the SQLite commit. Preserve all three directories and verify independent backups. Restoring the application data directory alone leaves a newer custody watermark visible. A torn update freezes reopening.
* Reopening replays the register, verifies both watermarks, archive hashes and historical evidence. Incomplete enrollment, unknown activity, a mismatched pin, missing receipt or evidence of rollback requires a separate investigation. Keep previous binaries and all original evidence in private custody. The historical real-order transports in this checkout are retired.

## Funding and inventory

| Item | Admission treatment |
| --- | --- |
| Paper Functional Acceptance | A BUY needs fresh, complete USD AvailableFunds and TotalCashValue. Observed planning capacity is their minimum capped at USD 2,000 and reduced by retained obligations. A SELL requires an independently observed current share, no open orders, and available funds for its fee after retained claims. |
| Strict Financial Validation | SettledCash, settlement and financing remain unverified. AvailableFunds can include margin. TotalCashValue can include unsettled cash. Neither establishes strictly settled purchasing capacity. |
| Historical holds | Count the declared BUY principal and fee reserve, the original SELL fee reserve, and its successor fee reserve separately. The successor's one-share reservation remains attached to the independently matched historical lot. The new register starts flat. |
| Later BUY and SELL | Each archived BUY permanently consumes its approved limit plus fee allowance. Each archived SELL consumes its fee allowance. A new SELL explicitly names the archived new BUY session that supplied the share. Old and uncertain shares cannot supply it. |
| Cash proceeds and charges | Sale proceeds and differences between reserved and charged fees provide zero new budget. The exact statement commission and the fee allowance serve different purposes. Broker balances are sampled afresh for each order. |

For opening holds H, each new completed round trip with BUY limit L and allowances B and S consumes L + B + S of the remaining 2,000 − H. The register accepts another BUY only when its own limit and fee fit the balance, the prior position is flat and all other checks pass. At realistic SPY limits this can permit a single additional round trip. The offline three-order test uses lower fictional limits to demonstrate reuse through three fresh CLI sessions. Timing, later fee corrections and unknown broker activity can still reduce the achievable count.

## One separately authorized foreground session

The Owner must first authorize the particular connection and proposed order, verify the Paper login, exact account, TWS API write setting and loopback port, ensure sole custody across manual/mobile/other API clients and older binaries, synchronize the Mac clock, and review current balances, obligations, positions and all orders. Any uncertainty stops the session. Keep a current independent record of the register head outside the Mac when assessing backups or suspected rollback.

The guarded execution design uses `--execute-paper-once` with the enrolled `--approved-source-sha256`, one `--side` (buy or sell), `--limit` and `--fee-budget`. Production accepts no root, endpoint, account, client ID, SDK replacement, peer, batch or replay argument. An admitted call stages SDK 1052.1 and allocates a fresh session and reference. A TTY digest binds the connection consent to its claim. A second, expiring TTY digest binds the one exact encoded order, current snapshot and risk calculation. This document, a merge, a previous approval and a historical MATCHED finding grant no authority to run either operation.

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
