# Targeted retained cash observation investigation

Read-only inspection on 2026-11-22 America/Los_Angeles (2026-11-23 UTC).
No real network request, BUY Slot read/write, TWS action or original evidence edit.

## Evidence selection and integrity

The only complete CashReadOnlyV1 attempt was
`921cbfd1d2b24eb0acc6dd2009558a94`. Selection used all four named artifacts,
profile, approved scope/source/deployment pins, UTC acquisition/approval bounds
and the supplied result signature, not directory modification time.
Acquisition: 2026-11-23T02:18:58.747965Z to 02:18:59.340323Z.

The files are owner-owned regular single-link 0600 files. Scope equals raw scope;
approval scope hash, source digest, deployment digest, result raw hash and wire
hash match. Account/client/generation/request binding was independently derived
from the approved intent and compared in memory. Account numbers and amounts
were never emitted. The merged source pin is
`cef2b32496f38cf795c8e0de6d52d7f648e7a5e169b9c0cc6f83e62f601982e7`.

The existing analyze_cash_evidence and pinned official decoder replayed every
retained frame and reproduced the original diagnostic exactly at acquisition-end
time. This is historical replay, not a present freshness claim or independent
Broker authentication. Twelve frames comprise one handshake and eleven
application packets; 22 decoded application callbacks match retained bytes,
plus local connectAck and connectionClosed. No partial trailing frame remained.

Actual written summary request: ID 9001, All, exactly
`SettledCash,TotalCashValue,AvailableFunds,BuyingPower`, 71 of 71 bytes, matching
the official protobuf builder. Actual response contains only AvailableFunds,
BuyingPower and TotalCashValue, once each, for USD and the expected account and
request. One matching SummaryEnd follows them. No summary field follows that end
in the retained tail. There is no alternate currency, suffix, same-name duplicate,
segment or SettledCash byte sequence in the entire inbound stream. This establishes
absence in retained native response, not a broker-side reason for absence.

## Native timing

Milliseconds relative to acquisition start:

| Event | Time |
| --- | ---: |
| API hello complete | 55.317 |
| Server handshake complete | 101.884 |
| startApi complete | 164.031 |
| nextValidId callback | 219.909 |
| managedAccounts callback | 219.965 |
| 2104/2106/2158 raw packets received | 223.219–223.508 |
| Summary request write complete | 287.715 |
| Informational callbacks dispatched | 287.904–288.070 |
| Three summary callbacks | 362.900–363.312 |
| SummaryEnd callback | 363.486 |
| Cancellation write complete | 420.390 |
| Local connectionClosed callback | 525.611 |

The request follows the handshake and initialization callbacks. Informational
packets arrived before the request even though callback dispatch occurred after
it. Callback order alone does not establish an early-connection defect here.
Official 2104/2106/2158 semantics are normal market-data, historical-data and
security-definition connection notifications. The analyzer's conservative
BROKER_ERROR_OBSERVED is retained unchanged, not treated as the omission's cause.
See https://www.interactivebrokers.com/docs/tws-api/doc/error/codes.

The matching cancellation payload and complete physical write were verified.
Retained lifecycle records show one successful physical close, no failed/unmatched
close, connectionClosed and no residual frame. Raw/result cleanup and transport
flags agree and faults are empty. Reader/queue shutdown booleans are the trusted
launcher's retained result; replay cannot inspect the already exited process.
A cancellation write is not an independent server acknowledgment.

Negotiated protocol/server version: 226. Approved/raw runtime metadata records
Python 3.12.16, official SDK 1052.1 and protobuf 7.36.2; source/deployment pins match
the unchanged candidate and fixed SDK staging validates again offline. The exact
TWS product build, account type, reset state, balance cache age and broker omission
reason are not established by these artifacts. No configuration readback ran.

Before/after SHA256, mtime_ns, inode, size and permission comparisons match for all
four originals. Redacted reproducibility details: replay-redacted.json and
inventory.json under /private/tmp/alphaforge-cash-followup-evidence/. No original was changed to remove findings.

## Official compatibility findings

Current Account Summary documentation and fixed SDK AccountSummaryTags still
include SettledCash. No explicit field-specific version/account restriction,
removal or replacement statement was found in the inspected official material.
The SDK's generic Account Summary minimum does not prove field availability.
https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary

Account Updates subscribes one account and emits account values, portfolio,
update time and accountDownloadEnd. SettledCashByDate contains date:value pairs;
future values are cumulative. Currency and BASE aliases, totals and -S/-C/-P
segments must remain separate. AccountReady=false makes the current update
potentially incorrect; completion and readiness are separate requirements.
The documentation does not specify the settlement date timezone/cutover or
justify mapping a date entry to executable current settled cash. updateAccountTime
is a system-time string, not proof of settlement or a fully specified UTC instant.
https://www.interactivebrokers.com/docs/tws-api/doc/accounts/updates

The documentation changelog adds SettledCashByDate on 2026-10-29, without a stated
minimum TWS build or SettledCash deprecation.
https://www.interactivebrokers.com/docs/tws-api/changelog

Production release notes 10.47 introduce an optional $LEDGER- prefix for
per-currency Account Updates keys, with differing new/upgrade defaults. Preserve
native key scope; do not normalize prefixed and unprefixed keys together or change
TWS settings. Release 10.52 records Python protobuf 7.36.2.
https://www.ibkrguides.com/releasenotes/prod-2026.htm

Pinned SDK source supports reqAccountUpdates(bool, account), native protobuf
AccountDataRequest, and native plus projected account-value/portfolio/time/end
callbacks. It preserves arbitrary key/value strings; lack of a SettledCashByDate
constant is not a decoder limitation. No upgrade is necessary for a bounded
observation experiment. This is client-path compatibility, not proof this Paper
server will emit the desired field.

Conclusion: official evidence supports a separately authorized bounded Account
Updates diagnostic acquisition. It does not support replacing SettledCash,
admitting BUY funds, summing segments/currencies, or counting future settlement.
Root cause and current usable settled balance remain unknown.
