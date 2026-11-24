# Single-Mac Paper SELL V1.2

This release recovers one local V1.0 acquisition failure. Scope is one share of SPY,
conId 756733, sold LMT/DAY during regular trading hours in the Owner's personal
IBKR Paper account. The Owner approved the recovery policy. A real assessment,
deployment, retirement, connection and order each require operational authority.

## Evidence and custody

Enrollment completes at the durable closure-and-transfer commit in the original
Slot, after its sibling marker has been synced. A power loss between these two
writes can leave only a provisional marker. That surviving marker blocks
ordinary re-entry. Restoring just the marker directory in this window can hide
the prior closure approval. The Slot still holds the original reservation and
the process could not have sent a successor order. This is a pre-enrollment
rollback risk. Stop and preserve any provisional marker after interruption.

Before completed enrollment, a complete earlier local history may have replaced a later
history, concealing a declaration, order or other claim. After enrollment,
restoring the entire local state together can conceal closure, transfer and a
subsequent Paper order, allowing a duplicate. The Owner accepts these residual
risks for this controlled Mac. SQLite, local checksums, filesystem sync and
advisory locks provide no independent chronology. Broker-global history remains
unverified. Do not apply this policy to Live Trading.

The Owner must keep sole control of this Mac, Paper TWS login, all API clients,
other computers, manual/mobile orders and legacy software through dispatch.
An external client or a retained V1.0 executable can operate outside local
locks. Shut them down and verify the existing Paper login, account, loopback
port 7497 and write permission before starting. Stop on an unknown claim or
external activity. Preserve the original BUY reservation and all four files
in the original private PaperSellV1 directory, including its existing lock.

The launcher requires the inspected existing SELL file digest, historical
deployment digest, original XML and quiescent BUY-copy pins, and a newly
reviewed source digest. The historical deployment digest is the value approved
for the V1.0 checkout (SHA-256 of its resolved path, a literal colon and its
source digest). Fixing a local inspection digest during enrollment does not
establish what happened before it.

The original hash chain, checkpoint, single share, fees, claim, proposals and
both material identities must agree. The bound client and UUIDs must match the
V1.0 runtime types. Timestamps must follow the observed BUY, precede closure
review, and fit the recorded connect and acquisition windows. The pinned official SDK reconstructs every
outbound acquisition request and replays all captured callbacks from physical
reads. The incident has 21 wire records and 27 callback sources. The positions
request completes at record 11. The final physical read contains exactly the
77-byte position frame and its 8-byte end frame. The summary ends before the final SPY position
with omitted primary exchange. Its only unprocessed sibling is the complete
PositionEnd frame. Replay must reproduce the V1.0 rejection, teardown and
every recorded callback byte. A prepared order, declaration, partial request,
unaccounted packet, missing callback or ambiguous checkpoint blocks recovery.

## One uninterrupted Owner session

Use a reviewed clean checkout, isolated macOS Python 3.12.16, the locked project
dependencies, protobuf 7.36.2 and the pinned official SDK 1052.1 in its existing
local SDK directory. With no arguments the launcher displays its source digest.
The following invocation is for separately authorized future use only.

```sh
.venv/bin/python -I tools/ibkr_paper_sell_recovery.py --recover-once \
  --approved-source-sha256 "$reviewed_v12_source" \
  --original-deployment-sha256 "$historical_v10_deployment" \
  --original-sell-sha256 "$inspected_sell_digest" \
  --original-xml-sha256 "$original_xml_digest" \
  --preserved-buy-sha256 "$preserved_buy_digest"
```

1. Review the old identity, evidence commitments, accepted risks, retained fees
   and proposed successor identifiers on the controlling terminal. The distinct
   expiring closure phrase authorizes transferring one unused local share.
2. The process exclusively owns the original Slot. It creates and syncs one
   private sibling directory, PaperSellV12Enrollment, and its claim file. One
   SQLite transaction appends closure and transfers the share directly to the
   named successor. The old header and journal prefix stay intact. The old SELL
   fee reserve and original BUY cash and fee reserves remain held.
3. Enter a fresh minimum limit, fee allowance and other uncertain or committed
   SPY reservations. Consent separately to the Paper connection. The successor
   uses the new session and order reference, current bound managed account,
   positions, all open orders, contract details, live quotes and AvailableFunds.
   Risk deducts retained obligations. Conflicting orders, stale evidence or a
   changed account block dispatch.
4. Review and approve the exact fresh order on the TTY, including its terms,
   encoded order, snapshot, risk, closure commitment and rollback premises.
   The issuer commits the declaration and UNKNOWN checkpoint before handoff.
   The wire fence checks the lease, approval deadline, Kill Switch, current
   ingress, material pins and source at the physical write boundary.
5. Preserve both directories and the successor native journal. A complete or
   partial send, missing acknowledgement or error never enables another attempt.
   If execution stops after enrollment, including a crash before the SQLite
   closure commits, retain every artifact and freeze. There is no resume or
   cleanup command. The original launcher and direct first-SELL runtime remain
   closed. Interrupt the foreground session to stop. Once the declaration exists
   the send remains potentially effective, even after interruption.

## Synthetic verification

The verifier installs a Python audit hook denying all socket operations. Its
scripted peer consumes the official SDK's frames. The PTY case uses a synthetic
BUY database and Flex XML, drives the new launcher and checks the original SELL
inode, separate approvals, one encoded order and the native outcome. Faults
include a split physical order write, loss of acknowledgement, a stopped
dispatch, lock contention, and abrupt process exit during and after a SQLite
transaction. Restoring just the synthetic SELL file exercises the independent
local enrollment. Simultaneous full rollback is an accepted risk, outside the
claims of these tests. Process-loss simulation does not power-cycle a Mac.

```sh
.venv/bin/python -I tools/verify_ibkr_supervised_lifecycle.py \
  --sdk-source "$HOME/Applications/TWS API 1052.01/source/pythonclient" \
  tests/test_ibkr_sell_recovery.py tests/test_ibkr_paper_sell_wire.py \
  tests/test_ibkr_sell_position_compatibility.py tests/test_ibkr_paper_sell.py \
  tests/test_ibkr_paper_sell_inspection.py tests/test_ibkr_paper_buy_presend.py \
  tests/test_ibkr_paper_local_recovery.py
```

## Independent audit

An independent Astra High thread reviewed the initial implementation at
`c9198c4`. It reproduced admission of impossible physical reads, framing,
clock intervals and identity representations. It also identified the provisional
marker window and approval expiration during synchronization. The directed
fixes enforce the published physical boundaries, official runtime timing,
typed identity, BUY-to-review chronology and a second deadline check after
synchronization. Both approval screens disclose the enrollment boundary.

On `13f61d112cdfb23ab65d34cc4bb8a4f41b06f7e1` the reviewer concluded GO for
PR submission and Owner review. Its seven socket-denied SDK suites passed 310
tests with six controlling-terminal selections excluded. A separate independent
synthetic CLI case observed all four prompts and one order frame, retained the
original inode and history and refused another launch. Development ran all
316 cases, including its real controlling-PTY fixture. These counts overlap.
The reviewer independently recomputed the protected inventory from Git blobs:
four files changed, three were added and 168 are protected. The reviewed
source SHA-256 is
`1f3d0704f578e9949658629e8e6db198224a4db13a405ae726692e75f64b6e62`.
The actual private incident, physical Mac power loss and Broker state were
outside this audit.
