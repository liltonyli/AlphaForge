# Supervised IBKR Paper BUY pilot

**Actual enrollment, Paper execution and final acceptance remain NO-GO.**
The Owner personally reviews the broker originals, accepts the stated coverage
and approves the exact order on a private foreground terminal. Independent
Astra High review covers the code and trading safeguards. Local TTY confirmation
records an Owner decision under exclusive control of this Mac. It provides no
independent signer identity or authentication of the broker's original files.

## Owner procedure

| Step | Owner action | What happens |
| --- | --- | --- |
| 1. Verify the account and evidence | Separately authorize the read-only cutoff. Check the Paper account, login, known writers, order views and filters, positions, USD cash, intervening activity, historical holds and the one-share limit and fees. | Prepare the private packet below. An unexplained change, missing source or active order stops the pilot. |
| 2. Enroll once, offline | Compare the terminal's evidence and digests with the retained broker originals. Read the scope and any residual exposure. Enter the displayed confirmation only if you approve offline enrollment for this exact pilot. | `OWNER_REVIEWED` binds the decision to the packet, account, deployment, cutoff, pilot and terms. If coverage remains `UNVERIFIED`, an order outside the reviewed views may still exist. |
| 3. Authorize one connection | With continuous custody in regular hours, authorize the one supervised Paper session. If the cutoff was refreshed, review its new evidence and digest on the terminal before proceeding. Then explicitly confirm the connection. | The first claim spends the single attempt before connection. Declining the connection after the claim also spends it. |
| 4. Approve the exact BUY | On the fresh native snapshot, verify SPY, one share, BUY LMT/DAY, SMART/USD, limit, fee allowance, cash, order reference and coverage. Enter the exact order confirmation while current. | `OWNER_APPROVED` applies only to this encoded order. Stop, lease, risk, current evidence and shorter order/quote deadlines still govern the physical write. |
| 5. Reconcile | Separately authorize read-only collection after the order. Match the retained approval and native archive against the broker confirmation, executions and fees, final position, working orders and intervening activity. | Local archive reports `independent_reconciliation=PENDING` and `functional_signoff=false`. Record the scoped result only on an unambiguous match. Uncertainty freezes the outcome; no second order or liquidation follows. |

Use the terminal directly under the Owner's exclusive control. A process with
control of the terminal or execution account can compromise the interaction.
Keep automation, shared terminals and remote input out of the real approval
session. The [release checklist](IBKR_PAPER_V1_ACCEPTANCE.md#release-checklist)
records the evidence and remaining acceptance conditions.

The foreground design is scoped to one SPY share, conId 756733, LMT/DAY in XNYS regular hours. The supported installation is one reviewed checkout and Python installation, one macOS user and one personal Paper TWS login on IPv4 loopback port 7497. The enrolled account and client ID come from the canonical historical journals. A monitored, broker-connected acceptance has yet to take place.

## Offline preparation and enrollment

With no arguments, the isolated launcher reports DISABLED and its repository source fingerprint. This mode reads only the checkout. The official SDK has its own 235-file manifest. Keep Python 3.12.16, protobuf 7.36.2, the locked project dependencies, the reviewed interpreter executable and venv under exclusive custody.

```sh
.venv/bin/python -B -I tools/ibkr_paper_operational.py
```

### Preparing a scoped Owner review with before/after evidence (v4)

Before scheduling a trading session, use a separately authorized T0 observation
to demonstrate private wire capture and offline replay on the deployed version.
The retained public count predates that option. The source-format check needs
no open exchange, enrollment or pilot claim. Keep that file separate from
the subsequent real cutoff. From the reviewed checkout, use
`ibkr_active_orders_once.py --observe-once --client-id <unused-read-ID> --approved-source-sha256 <pin> --save-private-original capability-check.json` only after the separate consent. Then use the offline
`ibkr_paper_pilot_review.py --review-bindings <pins.json> --approved-source-sha256 <pin> --order-capture capability-check.json`.
Read the private result and verify the raw digest, original completion and
limited scope. This exercise uses neither first/last nor a pilot packet.

For a future authorized cutoff, pin the launcher to the newly audited checkout,
interpreter and matching source fingerprint. Previously issued trial launchers
point to their original checkout and private trial directory. `AF_WORK` is the private
preparation directory containing
the existing `pins.json`, `receipt.edit.json` and `owner-attestation.txt`.
`AF_CONFIG` points to the existing private local configuration review.
`AF_PY` is the reviewed interpreter, `AF_SRC` the reviewed checkout and
`AF_PIN` the independently reviewed source digest. Keep the original
pilot ID, terms, channel inventory, pins and completed December 1 packet.

1. Before timing, stage the TWS Paper Account Window and daily Expanded Audit
   Trail. Verify the selected account/login, local report day, all portfolio
   instruments, visible activity scope and exclusive control of every known
   writer. Check for local untransmitted instructions. The existing local
   configuration review and the Owner's scheduled-channel finding retain
   their actual scope. Choose an unused T0 observer client ID for the
   separately authorized query. Reserve one new 0700 session directory under
   `AF_WORK` with a short, unique basename using `mktemp -d`. Save all new
   files directly there. Keep auto-sync and shared folders out of this path.
2. Before `first`, re-open the Expanded Audit Trail, personally check the
   selected weekday in TWS, and set its actual local calendar date as
   `AF_REPORT_DAY` in ISO form (YYYY-MM-DD). Keep the same Paper login, account,
   date, report scope and filters through both prints. Print **all pages** to
   PDF as `activity-before.pdf` directly into the fresh session directory. Run
   the offline baseline command below immediately. It binds the exact prior PDF
   and the selected date to a private clocked manifest. It checks the PDF print
   time, file save time and local date. Keep both files in place.
3. After read-only collection is authorized, record `first.json`. Run the two
   read-only tools individually with their own foreground TTY consents.
   The cash tool uses its default Account Summary profile. Its result
   must be complete. Confirm the T0 observation completed and the private
   original was saved. An anomaly or interrupted acquisition stops collection.
4. In TWS refresh **Account Window → File → Export Portfolio** and export
   to `positions.csv`. Re-open a fresh **Expanded Audit Trail** with the same
   selected date and scope. Print all pages again as `activity.pdf` directly
   into this session directory. Verify both filenames, nonzero sizes, current
   login, account selection, filters, day, visible rows and export
   contents on screen. Maintain control and monitor activity between these
   exports and through session close. Record `last.json` immediately afterward.
   The PDF print times, local save times, observation clocks and the FIX
   message times describe different events. Owner supervision binds the selected
   TWS view and covers the gaps between observations. The snapshots provide
   no certified Broker through-time.
5. Assemble the sources. The tool discovers the sole cash attempt in this
   interval and replays both native queries. It copies the original bytes,
   preserves native save times, binds the same pilot and checks retained
   liabilities. It prints `UNVERIFIED` with Owner review pending. A failure
   leaves the sources available privately. Preserve the session directory.

These commands show the separate steps. Set the deployment variables above
and `AF_T0_CLIENT` before starting. Use the same terminal for the blocks below.
Stop on each refusal. Record the final
clock only after both native exports. Run the observation commands only with
the corresponding read-only authorization.

```sh
umask 077
AF_SESSION=$(mktemp -d "$AF_WORK/trial-XXXXXXXX")
printf '%s\n' "$AF_SESSION"
```

Print the baseline into that directory, then run the following command using
the date you verified in TWS.

```sh
"$AF_PY" -BI "$AF_SRC/tools/ibkr_paper_pilot_review.py" \
  --activity-baseline "$AF_SESSION" --selected-day "$AF_REPORT_DAY"
```

After the tool confirms the baseline was recorded, start the authorized cutoff.

```sh
(set -C; "$AF_PY" -BI "$AF_SRC/tools/ibkr_paper_pilot_review.py" --observation-clock > "$AF_SESSION/first.json")
"$AF_PY" -BI "$AF_SRC/tools/ibkr_active_orders_once.py" --observe-once --client-id "$AF_T0_CLIENT" \
  --approved-source-sha256 "$AF_PIN" --save-private-original "${AF_SESSION##*/}.json"
"$AF_PY" -BI "$AF_SRC/tools/ibkr_cash_readonly_once.py" --observe --approved-source-sha256 "$AF_PIN"
```

After the post-`first` prints/exports, list both files in a second Terminal using
the actual session path. Confirm `activity.pdf` and `positions.csv` are present
with nonzero sizes. If TWS supplies a default name, verify the file and rename
it in this directory while the collection is still open. Preserve both PDFs
in full. Record `last` after checking for intervening activity.

```sh
(set -C; "$AF_PY" -BI "$AF_SRC/tools/ibkr_paper_pilot_review.py" --observation-clock > "$AF_SESSION/last.json")
"$AF_PY" -BI "$AF_SRC/tools/ibkr_paper_pilot_review.py" --review-bindings "$AF_WORK/pins.json" \
  --approved-source-sha256 "$AF_PIN" --config-original "$AF_CONFIG" --prepare-scoped "$AF_SESSION"
```

The reader compares complete visible records and their occurrence counts.
An added, missing or changed record, including an extra identical status,
stops the cutoff. A supported prior-day status can be explained by a matching
pre-window observation. FIX timestamps within the window, unknown events and
invalid time ordering still stop review. The CLI reports a controlled reason
code on refusal. Preserve the directory and its originals for diagnosis.
An old packet with only the later PDF supplies no baseline evidence and
cannot be promoted to v4.

Any open order, nonempty security table, activity in the window, unparseable
source, identity or cash discrepancy, loss of custody or expiry freezes the
trial. Preserve the packet. The proposed scope covers API-visible orders,
the selected TWS activity and portfolio, and account-specific USD cash.
Other-channel orders, delayed delivery and changes between reads or before the
physical write remain possible. The Owner must explicitly accept that risk at
the subsequent offline enrollment TTY. The existing 15-minute outer cap and
all shorter quote, snapshot and order deadlines apply.

### Preparing a v2 review packet


Prepare the fixed account, pilot ID and terms before starting the observation
clock. Keep originals and private bindings outside Git.

1. Use the independently retained historical pins in a private 0600
   `pins.json` with keys `buy_journal`, `buy_confirmation`, `sell_journal`
   and `sell_confirmation`. From the reviewed checkout and interpreter, run
   `tools/ibkr_paper_pilot_review.py --review-bindings /private/path/pins.json --approved-source-sha256 <reviewed-fingerprint>`.
   The 0700 work directory containing the pins must be outside operational
   custody. The helper returns private account, client, source, deployment,
   history, register and hold bindings from locked offline replay.
2. Copy the [blank v2 evidence draft](ibkr_paper_pilot_receipt.template.json)
   into a private 0700 packet directory as `receipt.json`. Fill in the
   bindings, one 32-character lowercase hexadecimal pilot ID, exact limit,
   fee allowance and ceiling. Once authorized, run
   `tools/ibkr_paper_pilot_review.py --observation-clock` on the deployment
   Mac before the first observation and at the end. Record both checkpoints,
   source times and zones, handoff and expiry. The maximum from the first
   checkpoint to physical send is 15 minutes on the same boot.
3. For each known writer, identify its user, channel and applicable API client
   ID. Map it to a complete broker view or a documented exclusion. Include
   manual TWS, web, mobile, API, scheduled and untransmitted instructions.
   Record observed scope, filters, pages and counts for working, held,
   conditional and attached orders. Reconcile positions, AvailableFunds,
   TotalCashValue and executions/activity. Retain any Owner attestation
   separately from broker evidence. The template and the originals belong in
   the packet directory, with exact filename/SHA-256 mappings, files mode
   0400/0600 and a maximum of 32 MiB of originals.
4. Keep account-wide coverage `UNVERIFIED` where known channels are accounted
   for and the broker does not guarantee that the views exhaust the account.
   `VERIFIED` requires an independent broker scope original bound to a
   specific complete view and instant. A precheck using `--check-packet`
   with the bindings command above only checks draft consistency. No approval
   can be supplied in a file, environment variable or command-line argument.

Enter findings only after checking the relevant original. These draft fields
describe observations for the Owner to review.

| Draft field | Accepted value or record |
| --- | --- |
| Writer state | `EXCLUSIVE_OWNER`, `CONTROLLED_DISABLED`, or `NO_CONFIGURED_ISSUER` with evidence of exclusion. Identify each configured API client by number. |
| Working view | `TWS_ACTIVITY`, `CLIENT_PORTAL`, `MOBILE_ORDERS`, or `BROKER_EXPORT`. Specify `ALL` or lists of users/clients, `ALL` instruments, and `ALL_WORKING_HELD_CONDITIONAL_ATTACHED` states. Record the complete pages and actual count. |
| Source exclusion | `CANNOT_CONTRIBUTE_OUTSTANDING_OR_FUTURE_INSTRUCTIONS` with its own supporting original. Logging out alone leaves prior orders unresolved. |
| Owner observations | `ALL_KNOWN_ISSUERS_INVENTORIED_NO_UNEXPLAINED_ACTIVITY`, `EXCLUSIVE_FROM_FIRST_OBSERVATION_THROUGH_SESSION_CLOSE`, and `CONTINUOUS_EXCLUSIVE_CUSTODY_NO_ACTIVITY` for the documented handoff. |
| Verified cutoff only | `account_wide.grade=VERIFIED` plus `broker_scope_original`, the complete `view` ID and its `instant`. For limited coverage the grade is `UNVERIFIED`. |

### Enrollment

Offline enrollment uses `--enroll-history`, `--cutoff-packet`, the independently reviewed `--approved-source-sha256`, and all four independently retained pins (`--buy-journal-sha256`, `--buy-confirmation-sha256`, `--sell-journal-sha256`, `--sell-confirmation-sha256`). Obtain separate Owner consent. Review all displayed historical claims, exact account, cutoff grade and pilot terms on the controlling terminal. The enrollment action disables Python sockets and has no connection or trading permission.

* In the existing PaperBuyV1 and PaperSellV1 slots the verifier holds shared nonblocking locks, opens the originals read-only, compares the canonical BUY to its preserved copy, and replays SQLite bytes in memory. It verifies the retired BUY failure, both successor SDK writes, acquisition callbacks, the SELL closure/transfer and its Enrollment receipt, and the retained post-send conflict. Both independent first-trade TCFs must match their respective account, order references, terms and times. The detached SELL finding retains MATCHED alongside local CONFLICT. The operational header also retains the prior identities and exact cash, fee and lot claims. SDK replay at the original approval cutoff verifies the historical native funds, quote, source digest, capacity, planned debit and expiry. The original BUY financial evidence hash remains bound to the pinned journal. The issuer did not persist every input timestamp to that composite hash, so independent recomputation of that hash is unavailable.
* Enrollment creates PaperOperationalV11 and PaperOperationalV11Enrollment in the fixed AlphaForge Application Support directory, plus AlphaForgePaperV11Custody alongside that application directory. These three private paths bind one register, the checkout, executable, account and legacy evidence. A different root, client ID or session cannot select a second register. New events advance both independent watermark directories before the SQLite commit. Preserve all three directories and verify independent backups. Restoring the application data directory alone leaves a newer custody watermark visible. A torn update freezes reopening.
* Reopening replays the register, verifies both watermarks, archive hashes and historical evidence. Incomplete enrollment, unknown activity, a mismatched pin, missing receipt or evidence of rollback requires a separate investigation. Keep previous binaries and all original evidence in private custody. The historical real-order transports in this checkout are retired.

## Funding and inventory

| Item | Admission treatment |
| --- | --- |
| Paper Functional Acceptance | The BUY needs fresh USD AvailableFunds and TotalCashValue. Observed planning capacity is their minimum capped at USD 2,000 and reduced by retained obligations. The exact terms must also fit the Owner-reviewed pilot ceiling. |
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
The foreground connection consent binds the Owner-reviewed cutoff to its claim. The
second, expiring consent binds that cutoff, the encoded order, the fresh
snapshot and the risk calculation. Neither a historical MATCHED finding nor
an earlier consent permits an order.

Keep existing enrollment, attempted orders, archives and witness files in place.
A prior source version or packet cannot confer a fresh allowance. A protected
state or deployment mismatch requires investigation before any real action.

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

The historical audit of `181e933c4df08de7b8750c3ecc0ee356835d4a57` covered
that revision's authorization contract and source fingerprint. Its reviewer ran
22 pinned-SDK operational cases with both network denials. All passed in 20.01
seconds with one forkpty deprecation warning. The Owner-reviewed contract
requires a separate audit of its exact source and separate real-operation consents.
