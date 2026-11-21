# Offline native cash evidence diagnostics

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
