# Native cash evidence diagnostics

**Revision status (2026-11-21):** the original offline-only delivery at
`4a667f599cbd925d9c94d735c43d52b277abeff1` is preserved below as historical scope.
The current increment adds the default-disabled read-only entry described in
**Current one-shot read-only entry** at the end of this document. That section
supersedes the original statements that no CLI/acquisition profile exists and
that future acquisition is only a plan. Earlier offline-analysis audit acceptance
does not cover this new entry; independent incremental review is required.
The upstream missing-field cause remains unresolved, and neither increment grants
trading authority or approval to use the real entry during development.

This delivery is an offline diagnostic library, not a cash-source repair or a
new acquisition profile. `DIAGNOSTIC_READY` means that the supplied native bytes
were replayed and compared successfully. It does not mean cash is complete,
current, authenticated, usable, or authorized. The upstream reason for an omitted
cash field remains `UPSTREAM_INDETERMINATE`, including when the actual request
contains that field and the returned stream ends without it.

The existing BUY requirement for USD SettledCash, TotalCashValue, AvailableFunds
and BuyingPower is unchanged. No other value substitutes for SettledCash. Missing
values are never zero-filled. No CashObservation, financial assessment, grant,
reservation change, terminal approval or execution object is produced.

## In-memory evidence contract

`alphaforge.ibkr.cash_diagnostics.analyze_cash_evidence` accepts immutable tuples
of existing WireRecord and CallbackBridge Capture records, a retained binding,
an independently selected expected binding, and an explicit UTC analysis time.
The supplied SDKBindings must come from the existing integrity-pinned
`stage_sdk` context. This is trusted local Python, not containment of hostile
code or authentication of caller-created evidence.

The library opens no file, database, canonical Slot, lease or socket. It does not
call `recover_slot`. A caller may supply evidence already loaded from a protected
consistent copy or a read-only in-memory SQLite image; the caller must verify
schema, hash chains, checkpoint consistency, bounded input, ownership and copy
provenance before constructing these inputs. Copy creation must not mutate the
original Slot or its sidecars. This delivery adds no file loader, CLI or broker
activation entry point. Existing BUY `--execute` must never be used to diagnose
cash. The original Slot, approval state and reservations remain untouched.

The analyzer checks:

- Retained/expected account, client, session, generation, request and acquisition
  time binding; contiguous wire/callback sequences and bounded source bytes.
- Complete begin/write pairs, exact API hello, startAPI client, and actual
  account-summary frame bytes for the exact request ID, group `All` and four
  required tags. Both classic and protobuf representations use the official SDK
  framing/builders. A completed socket write proves only a local write result.
- Every retained inbound frame, including split and combined reads, the server
  handshake, and every subsequent official SDK decoded callback. Unknown,
  truncated, undecoded or unretained packets reject the native evidence. The
  existing quiet official decoder is reused without constructing an EClient,
  reader, transport or network connection.
- Byte-identical typed callback sources, packet/message IDs and order against
  retained CallbackBridge encodings, including the native protobuf callback and
  its classic projection. Application callbacks cannot predate complete ingress.
  Only the known empty local connect/close notifications are handled separately.
- Exact managed-account binding, matching completed summary request before any
  summary bytes, one ordered completion marker, unique required tags, exact USD,
  and finite nonnegative amounts. Missing end, duplicates, later values, request
  mismatches, currency/account mismatches and broker error callbacks are findings.
- Receipt freshness from the retained acquisition start and explicit analysis
  time, using the existing sixty-second limit. Historical evidence remains useful
  for diagnosis but is stale for a present cash claim. Receipt age never proves
  the age of the broker's underlying cached balance.

`EVIDENCE_REJECTED/NATIVE_EVIDENCE_INVALID` is a fixed redacted failure. Successful
replay returns `DIAGNOSTIC_READY` plus fixed findings and missing tag names only.
`CASH_FIELDS_OBSERVED_ONLY` is possible only without another cash finding and
still confers no authority. JSON includes no account/client/session identifier,
amount, arbitrary exception text, path or raw wire/callback material. Authority
properties are fixed false and the report cannot be used as a Boolean permit.
No report concludes that a broker response omission is caused by an unsupported
request, account configuration, API version, or upstream fault without evidence.

## Official semantics and unresolved cause

The [official account-summary API documentation](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary)
lists SettledCash among requested summary tags. A returned completion marker
terminates the initial delivery; it cannot synthesize an absent field. The pinned
1052.1 client accepts an explicit tag string. Neither a constant in this repository
nor an SDK encoder alone proves what was actually written or returned.

The [official account-updates documentation](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/updates)
was read on 2026-11-21. It describes periodic account updates, warns that
AccountReady=false can accompany incorrect or outdated values, and documents
SettledCashByDate as a distinct field. These semantics do not establish the cause
of a particular missing summary value, or equivalence with another cash field.
No account-updates fallback or field translation is implemented here.

## Minimum future read-only acquisition plan — not authorization

If historical native replay cannot establish the upstream reason, the minimum
next experiment requires a separately reviewed, default-disabled read-only
profile and fresh explicit Owner authorization. None is activated by this work.
Its proposed scope is one connection, one verified Paper account/client/session,
one exact `reqAccountSummary(request_id, "All", four_required_tags)`, one matching
cancellation on completion or bounded timeout, and disconnect. Handshake/startAPI
are the only setup operations. No orders, positions, contract data, quote request,
account-updates subscription, multi-account/ledger expansion, retry or reconnect
belongs to this experiment. A mismatch stops; it never broadens the request.

Before that experiment, bind the approved source/deployment, pinned SDK/runtime,
request parameters, endpoint, client/session and account. The Owner must inspect
current Paper identity and account readiness without changing TWS settings.
Persist UTC acquisition start/end, monotonic ordering, complete physical writes,
all ingress and callbacks, software/source fingerprints and immutable evidence
hashes in a separate private diagnostic destination. Do not reuse, reset, rename,
retire or rewrite the historical BUY Slot or reuse its consumed authorization.

The one bounded acquisition ends within sixty seconds. Completion requires the
matching summary-end event after complete request write and unambiguous account
and USD fields; any missing field, conflict, error, stale time, unfinished frame
or teardown fault is retained and stops the result. Cancellation/close completion
must be recorded separately; local cleanup is not a broker-level guarantee. Do
not wait through periodic updates to relabel old values as fresh. Missing data
requires an independently justified next investigation, potentially an IBKR
support explanation, not a new BUY attempt or an unreviewed fallback.

Even a successful future read-only diagnostic grants no BUY or SELL authority,
no Slot rearm, no financial proof upgrade, and no budget spending. Existing
financial, consent, source, reservation, Kill Switch, uncertainty and one-use
execution boundaries require their own unchanged review and Owner actions.

## Historical retained-stream investigation (2026-11-21)

The coordinating investigator separately inspected the historical Slot through a
read-only in-memory image, verified its schema, journal hash chain and checkpoint
projection, and replayed its complete retained inbound stream under the pinned
SDK. The development agent did not access that private evidence. Original file
hashes and modification times were checked against the pre-inspection baseline
and remained unchanged. No recovery API, broker connection or execution launcher
was used.

The retained account-summary request was 71 bytes, with request ID 9001, group
`All`, and the exact tag string
`SettledCash,TotalCashValue,AvailableFunds,BuyingPower`. It matched the official
`createAccountSummaryRequestProto` output and framing byte for byte. Its retained
completed write recorded 71 of 71 bytes.

Server version was 226. Complete framing produced 21 inbound packets: one
handshake and 20 application packets, with no unfinished frame. The official
SDK produced 40 callbacks; their source bytes, packet identities and names matched
all 40 retained application callbacks exactly. The two additional retained local
notifications were connectAck and connectionClosed.

The raw response contained exactly three account-summary records, for
AvailableFunds, BuyingPower and TotalCashValue, each with the expected request,
account and USD currency. There was no alternative prefix or currency carrying
the missing field. The sole SummaryEnd was the final application packet. No
SettledCash text occurred anywhere in the retained inbound bytes.

This supports a narrow conclusion: the actual request included SettledCash, and
no loss between the retained raw stream, official SDK decoding and retained
CallbackBridge projection was found. The field was absent from the retained raw
response itself. Its upstream reason remains unknown. Account type, a TWS defect,
or another upstream cause has not been established.

The analyzer returned `DIAGNOSTIC_READY` with `REQUIRED_CASH_MISSING`,
`EVIDENCE_STALE_OR_FUTURE` and `BROKER_ERROR_OBSERVED`. Historical error-callback
codes 2104, 2106 and 2158 were informational notifications; their presence is not
evidence that they caused the missing field. The analyzer conservatively reports
any error callback rather than silently discarding it.

For this forensic replay only, the supplied time envelope used the original Slot
creation timestamp and bounds derived from the earliest retained monotonic time
and last callback time. These are enclosing reconstruction bounds, not a claim
that the original acquisition session start was recovered exactly. The historical
replay cannot satisfy present receipt freshness or produce executable cash
observations. Existing NOT_SENT/CONFLICT state and retained commitments remain
unchanged and do not permit retry.

## Current one-shot read-only entry

The new `tools/ibkr_cash_readonly_once.py` launcher defaults to `--describe`.
Default execution computes the source fingerprint and prints fixed offline state;
it does not import/stage the broker SDK, open a terminal or socket, acquire a
lease, or create evidence. `--execute`, fake transport, approval-file/environment
and arbitrary evidence-destination options do not exist. No original BUY gate,
Slot, proposal, reservation, deployment or source file is read or changed.

Explicit `--observe` is a separate entry, requiring an independently reviewed
source digest and fresh controlling-terminal consent. Its only SDK request
operations are startApi, reqAccountSummary and cancelAccountSummary. The exact
query is request 9001, group All, tags
SettledCash,TotalCashValue,AvailableFunds,BuyingPower. One connection, one query,
one matching cancel attempt, and disconnect are permitted. There is no retry,
reconnect, account-updates/ledger fallback, quote request, positions, order request,
order binding, setting change or purchase. The three official protobuf payloads
are precomputed and must match bytes at the transport handoff. The shared SDK
method and message-ID gates remain closed; the positive client ID excludes the
special client-zero profile. FakeSocket tests verify the complete outgoing list
is API hello, 271, 262, 263 and explicitly attempt forbidden SDK calls while the
connection is open, including reqAutoOpenOrders and placeOrder.

The transport, reader, framing, quiet official decoder, pinned source staging,
OperatorTerminal, PrivateEvidence and LocalClientLease are reused. No order
runtime or financial issuer is entered. Required runtime remains isolated macOS
Python 3.12.16, official SDK 1052.1 with the existing fixed source manifest and
protobuf 7.36.2. This increment does not install dependencies, invoke paid services,
or change uv.lock. Missing/incompatible dependencies stop before connection.
Server versions 219–226 are the bounded protobuf profile; no protocol fallback is
attempted.

### Owner inputs and commands

The delivery coordinator filled the concrete command below from the frozen
source inventory. It applies to this reviewed worktree, not an arbitrary merged
or edited checkout. This document is not fresh Owner authorization; no real
`--observe` command was run during this development.

Offline inspection, requiring no broker SDK installation:

```sh
cd /private/tmp/alphaforge-buy-cash-evidence
.venv/bin/python -I -B tools/ibkr_cash_readonly_once.py --describe
```

Future independently approved real entry, only after the reviewed source and
runtime are selected by the Owner:

```sh
cd /private/tmp/alphaforge-buy-cash-evidence
.venv/bin/python -I -B tools/ibkr_cash_readonly_once.py --observe \
  --approved-source-sha256 2d746b7b60aabf80efc1abe35210c2216b4b9506588e02f8d90e1d8f3c9162b1
```

The explicit SDK path, when needed, is:

```text
--sdk-source '/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient'
```

The launcher already defaults to that SDK location under the OS account home.
It derives home from the OS account database, not HOME. The Owner does not create
a JSON config, proposal, risk limit, fee reserve, session identifier or request
fields. It asks only for the current Paper account in hidden controlling-terminal
input, generates a positive client ID and session, then displays the full exact
scope and asks for a digest-bound phrase plus Enter. Each input has sixty seconds;
the connection consent is fresh and independent of all historical BUY approvals.
A generated client collision or an incorrect account stops the attempt; there is
no automatic alternate-client retry. The scope includes the lease epoch, source,
deployment/interpreter/SDK location digest, SDK/runtime versions and query tags.

Evidence is created automatically in the fixed, separate OS-home directory
`Library/Application Support/AlphaForge/CashReadOnlyV1/<attempt>/`, with an owned
0700 directory and exclusive 0600 durable intent, approval, raw and result files.
The launcher rejects symlink ancestors and a destination resolving into a
PaperBuyV1 path; there is no destination flag that could redirect this operation
to historical state. The test-only subprocess harness substitutes its own
private temporary destination in memory under network denial. Production has no
such injection option. Never rename, delete or reuse historical BUY evidence to
run this diagnostic. A new diagnostic attempt does not retire or rearm a BUY Slot.

### Identity and unchanged TWS settings

The Owner freshly checks the Paper TWS login, exact account and readiness, the
fixed 127.0.0.1:7497 endpoint, and the generated client ID being unused. Port,
DU/DUR syntax and managedAccounts equality are supporting binding checks, not
independent cryptographic Paper authentication. The scope is explicitly
`OPERATOR_ATTESTED_AND_CALLBACK_MATCHED` only after the callback matches; otherwise
it is unconfirmed. No TWS permission or automatic-binding setting is read back.

Keep current TWS settings unchanged. This separate profile does not require
switching Read-Only API on or off: those read requests work without changing the
existing API write setting, and its closed method/payload gates prevent this
process from requesting an order even if API writes are currently enabled. This
is a property of the bounded software path, not proof about other clients,
manual activity or broker configuration. The scope records
`UNCHANGED_NOT_READBACK`. Existing profiles' identity/configuration/activation
gates are unchanged; this profile does not bypass or grant their permissions.
No reqAutoOpenOrders call is allowed or sent, and no statement is made that the
broker's global automatic-binding setting was verified.

### Completion, cleanup and diagnostic interpretation

After exact fresh consent, source/lease identity and both UTC and monotonic clocks
are checked before socket creation, physical connect and each outbound write.
Receive uses the existing lease and monotonic-deadline checks; it does not run the
activation's source/UTC authorization guard on every socket read. Final reporting
rechecks source and binding. Disconnect deliberately has no fresh-authorization
guard so expiration or source failure cannot prevent physical cleanup. Connection
authority lasts less than thirty seconds. The handshake wait is bounded to three seconds and the single initial
summary wait to ten seconds; matching end, absence, mismatch, interruption or
timeout leads to one cancel attempt and disconnect. A short bounded post-cancel
drain retains late callbacks. Invalid or expired authority never reopens a failed
boundary solely to send cancellation. A cancellation write does not certify
broker cancellation; it is reported separately.

All observed wire bytes, callbacks, exact acquisition start/end UTC and monotonic
times, lifecycle records and fixed failure codes are retained before reporting.
The raw artifact has scope/source/runtime metadata and output hashes. The existing
offline analyzer replays the complete actual retained stream using that exact
runtime binding; these times are not the forensic enclosing bounds used for the
historical investigation above. No CashObservation, assessment, grant or order
object is constructed. Broker information codes 2104, 2106 and 2158 are retained
and separately classified; their presence does not explain missing SettledCash.
Other error callbacks stop acquisition and remain in raw evidence.

Public JSON separates collection completion, transport fencing, cancel-write
completion, overall cleanup, native diagnostic, field adequacy, receipt freshness
and upstream cause. It contains no account identifier, cash amount, raw payload or
arbitrary exception text. A completed collection with missing SettledCash can be
`DIAGNOSTIC_READY` while fields are `INCOMPLETE_OR_CONFLICT`; it is not a financial
success. Current receipt age does not establish the age of the broker's cached
balances. `UPSTREAM_INDETERMINATE` remains the cause label. All authentication,
funding and execution flags remain false.

Complete cleanup requires successful cancel write, positive physical-close
confirmation without a failed/unmatched close, the native close notification,
joined reader, empty packet queue and no half-frame. A close flag alone is
insufficient. Transport/reader/ingress uncertainty retains the local lease in
that process; process exit is not a financial evidence upgrade. Source/clock or
scope changes that prevent cancellation report incomplete cleanup. A constructor
failure before startApi has no transport: construction itself never opens a
socket, and its lease may close. KeyboardInterrupt during consent or acquisition
is a recorded stop, not approval or success. Evidence-write failure prevents a
successful return. No cleanup failure, missing field or historical authorization
permits automatic retry or a BUY invocation.
