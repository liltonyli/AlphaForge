# First Paper SELL V1.1

This document records the V1.1 decision. The separately approved Single-Mac
Paper policy has a dedicated [V1.2 recovery launcher and runbook](IBKR_PAPER_SELL_V12.md).

**Operational decision: NO-GO.** The first SPY SELL identity remains claimed with
one share and its original fee reservation. Its journal reports local
`CLAIMED / NOT_SENT`. Broker-global history is unverified. The original BUY
slot, Flex XML, preserved BUY copy and SELL evidence remain in Owner custody.
This release adds no operational approval, closure, release or successor.

## Compatibility and forensic baseline

An earlier authorized read-only replay used the historical source inventory
`2da0034e95181ce73ecdc87db3b86f7c2c00a1024dee352b00da2246a70ff4ad`,
SDK 1052.1, protobuf 7.36.2 and negotiated version 226. The current development
used synthetic inputs exclusively. The prior replay verified 21 wire records
and 27 callback sources, including the teardown callback. The account and order
identifiers and original private bytes are excluded from this repository.

| Physical record | Historical observation |
| --- | --- |
| 11 | Completed positions request. |
| 19–20 | Account summary and its end passed. |
| 21, first 77 bytes | Packet 13, inbound ID 261, callback 26. The bound account held one SPY share, conId 756733, STK/USD on ARCA. The optional primaryExch field was absent. The shared V1.0 validator raised bootstrap_missing_field before the classic position callback. |
| 21, remaining 8 bytes | Complete ID 262 PositionEnd frame. The failed pump left it unprocessed. Connection closure produced callback 27 and residual-ingress diagnostics. |

V1.1 retains the wire bytes and the presence-preserving protobuf source. During
pre-send SELL acquisition only, the missing-field branch requires the bound
account, explicitly present SPY core identity, ARCA exchange, one share, and
the observed stock contract shape. The independently reconstructed SDK callback
must match the retained classic callback source, including the empty SDK
primaryExchange. The decoder must emit exactly the protobuf/classic pair in
order within its packet. The end marker has its own pair and request window.
BUY, openOrder and post-send position validation keep the existing presence
requirements. The independent contract-details stream still requires SMART/ARCA.
Receipt of a position grants no approval.

## Why recovery stops

The original launcher pinned source, Flex XML and a preserved BUY database.
The historical SELL identity, callbacks, wire and final checkpoint reside in
one replaceable database. A hash chain and shared lock verify the supplied
snapshot internally. Restoring an earlier copy can restore the chain too.
The Owner has confirmed no known independently retained full SELL checkpoint
and no independent consumption record covering retirement and successor use.
A checksum taken now cannot establish either historical fact.

The normal launcher and direct runtime entry reject operational execution
before opening the directory, TTY, lease or SDK connection. Deleting the slot,
changing client or proposal identity, presenting valid V1 pins or restoring a
previous snapshot cannot reopen either entry. This applies to the reviewed V1.1
code. Separately retained V1.0 executables are historical evidence and must stay
out of operation. The new source does not revoke code on another machine.

With no arguments the launcher describes the disabled profile. Explicit
`--inspect-state` verifies the local journal under its quiescent read-only lock.
Explicit `--assess-presend` performs the same read-only inspection, reports
`NO_GO` and exits with status 1. An unavailable or invalid snapshot also blocks
eligibility. Neither output carries closure, successor or order authority.
Production inspection requires its own Owner authorization.

## Contract for any future design review

1. Verify a previously independent commitment to the original complete private
   journal, identity, source/deployment and material pins. Prove custody and
   coverage through teardown. A new enrollment alone cannot qualify V1.0.
2. Verify all physical request/receipt bytes, callback order and originating
   requests with the historical pinned SDK. Require a complete sealed pre-send
   history, zero PREPARED/declaration/order-write evidence, and no conflicting
   or missing evidence. Any declared, partial, uncertain or incomplete handoff
   keeps its reservation.
3. Require a rollback-resistant independent consumption record keyed to the
   original BUY execution and SELL attempt across clients/profiles. Coordinate
   it with an append-only retirement event in the same journal under exclusive
   locks. A crash or uncertain commit must block both release and succession
   until the histories can be reconciled. Only exact, expiring Owner TTY
   consent could retire the old identity and release its verified unused local
   share reservation once. Historical evidence must survive.
4. Any eligible successor would consume a separate one-time claim and require
   fresh session, order reference, Owner-entered limit and fee budget. Reacquire
   current account, positions, all open orders, contract, quotes, risk, lease
   and Kill Switch evidence before a separate approval and durable declaration.
   Local closure could never authorize transmission.

No closure or successor transitions are implemented for the legacy incident.
Deployment, real private-state assessment, a future recovery implementation,
any real closure and any new connection or order each need separate authority.

## Independent review and verification

An independent Astra High thread verified the baseline at
`39e64455af9b013f05e1e820e0dc2775022d9bdd` and performed a separate safety
decision before implementation. It found the original deployment and BUY pins
insufficient to authorize retirement or a successor across rollback.

The reviewer then exercised the implementation. A hash-consistent malformed
BROKER payload originally escaped the assessment as an AttributeError. On
re-review, a numeric checkpoint containing Decimal(1) passed the old equality
check but failed CLI JSON serialization. The final assessment returns a fixed
denial for parser failures and requires a native integer share reservation.
The real CLI now exercises both findings and the boolean variant through
synthetic SQLite snapshots. All iterations used the same feature branch.

The independent thread compared all 165 protected paths with the historical
manifest and confirmed five changed paths. On the final source inventory
`588e91f26a00d18ae1c55f5813a72d519c0c52647c7239af89bf79464b7d86a5`,
the reviewer ran the four SELL suites with the pinned SDK under socket denial:
107 passed, two controlling-PTY cases deselected. One separate protected-source
test passed. Verdict: GO for offline software review; operational NO-GO.

Development ran all four suites under the socket-denying verifier with a
permitted synthetic PTY: 109 passed. Coverage includes shared-read framing,
full callback comparison, wrong account/contract/quantity, missing or
out-of-order callbacks, failed windows, evidence replacement, competing locks,
Kill Switch, crash and uncertain commit at declaration, and complete/short
physical writes to a fictional peer. Repeated read-only assessments and an
absent, corrupted or restored DB all leave closure and successor unavailable.
Successful retirement, successful succession and live trading are outside this
NO-GO release. The portable affected suite passed 250 tests. These counts
overlap.
